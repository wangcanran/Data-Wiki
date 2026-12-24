-- MySQL 8.0.16+ / InnoDB. All DATETIME values use UTC.
CREATE TABLE IF NOT EXISTS branches (
 code VARCHAR(16) PRIMARY KEY, name VARCHAR(80) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
 code VARCHAR(16) PRIMARY KEY, branch_code VARCHAR(16) NOT NULL, name VARCHAR(100) NOT NULL,
 UNIQUE(branch_code,name), FOREIGN KEY(branch_code) REFERENCES branches(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS topics (
 id INT UNSIGNED PRIMARY KEY, category_code VARCHAR(16) NOT NULL,
 topic_key VARCHAR(80) NOT NULL, name VARCHAR(150) NOT NULL, scope TEXT NOT NULL,
 kind ENUM('topic','review') NOT NULL, sort_order SMALLINT UNSIGNED NOT NULL,
 UNIQUE(category_code,topic_key), UNIQUE(category_code,sort_order),
 FOREIGN KEY(category_code) REFERENCES categories(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS terms (
 id INT UNSIGNED PRIMARY KEY COMMENT 'Stable catalogue number',
 topic_id INT UNSIGNED NOT NULL,
 name TEXT NOT NULL, english TEXT NOT NULL, aliases TEXT NOT NULL, definition TEXT NOT NULL,
 active TINYINT UNSIGNED NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 version INT UNSIGNED NOT NULL DEFAULT 1 CHECK(version>=1),
 updated_at DATETIME(6) NOT NULL,
 missing_definition TINYINT GENERATED ALWAYS AS (OCTET_LENGTH(definition)=0) STORED,
 CHECK(CHAR_LENGTH(TRIM(name))>0),
 FOREIGN KEY(topic_id) REFERENCES topics(id),
 INDEX ix_topic_active_id(topic_id,active,id),
 INDEX ix_active_id(active,id),
 INDEX ix_active_missing_id(active,missing_definition,id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS term_sources (
 term_id INT UNSIGNED PRIMARY KEY, source_row INT UNSIGNED NOT NULL UNIQUE,
 source_json JSON NOT NULL COMMENT 'Immutable workbook record with formatting',
 FOREIGN KEY(term_id) REFERENCES terms(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS term_references (
 term_id INT UNSIGNED NOT NULL, line_no INT UNSIGNED NOT NULL,
 content TEXT NOT NULL, PRIMARY KEY(term_id,line_no),
 FOREIGN KEY(term_id) REFERENCES terms(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS classification_reviews (
 term_id INT UNSIGNED PRIMARY KEY, reason TEXT NOT NULL, suggestion TEXT NOT NULL,
 FOREIGN KEY(term_id) REFERENCES terms(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 username VARCHAR(80) COLLATE utf8mb4_0900_as_ci NOT NULL UNIQUE,
 display_name VARCHAR(60) NOT NULL,
 role ENUM('expert','reviewer','admin') NOT NULL, password_hash VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 active TINYINT UNSIGNED NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 created_at DATETIME(6) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sessions (
 token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 user_id BIGINT UNSIGNED NOT NULL, expires_at BIGINT UNSIGNED NOT NULL, created_at DATETIME(6) NOT NULL,
 INDEX ix_sessions_expiry(expires_at), FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS invites (
 code_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY, role ENUM('expert','reviewer') NOT NULL,
 created_by BIGINT UNSIGNED NOT NULL, expires_at BIGINT UNSIGNED NOT NULL, used_at DATETIME(6), created_at DATETIME(6) NOT NULL,
 FOREIGN KEY(created_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS invite_details (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 code_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
 code_hint CHAR(6) CHARACTER SET ascii COLLATE ascii_bin,
 encrypted_code VARBINARY(512),
 used_by BIGINT UNSIGNED,
 FOREIGN KEY(code_hash) REFERENCES invites(code_hash) ON DELETE CASCADE,
 FOREIGN KEY(used_by) REFERENCES users(id),
 CHECK ((encrypted_code IS NULL) = (code_hint IS NULL))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS revisions (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, term_id INT UNSIGNED NOT NULL,
 author_id BIGINT UNSIGNED NOT NULL, base_version INT UNSIGNED NOT NULL CHECK(base_version>0),
 reason TEXT NOT NULL, status ENUM('pending','returned','approved','rejected','stale') NOT NULL,
 reviewer_id BIGINT UNSIGNED, reviewer_note TEXT NOT NULL,
 created_at DATETIME(6) NOT NULL, decided_at DATETIME(6), parent_revision_id BIGINT UNSIGNED,
 FOREIGN KEY(term_id) REFERENCES terms(id), FOREIGN KEY(author_id) REFERENCES users(id),
 FOREIGN KEY(reviewer_id) REFERENCES users(id), FOREIGN KEY(parent_revision_id) REFERENCES revisions(id),
 CHECK(reviewer_id IS NULL OR reviewer_id<>author_id),
 INDEX ix_queue(status,created_at DESC,id DESC),
 INDEX ix_timeline(term_id,created_at DESC,id DESC),
 INDEX ix_term_status(term_id,status,id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS revision_notifications (
 revision_id BIGINT UNSIGNED PRIMARY KEY,
 read_at DATETIME(6),
 FOREIGN KEY(revision_id) REFERENCES revisions(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS revision_fields (
 revision_id BIGINT UNSIGNED NOT NULL,
 field_name ENUM('name','english','aliases','definition','references') NOT NULL,
 old_value TEXT NOT NULL, new_value TEXT NULL COMMENT 'NULL means unchanged, empty string means cleared',
 PRIMARY KEY(revision_id,field_name), FOREIGN KEY(revision_id) REFERENCES revisions(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ballots (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, term_id INT UNSIGNED NOT NULL,
 creator_id BIGINT UNSIGNED NOT NULL, reason TEXT NOT NULL,
 status ENUM('open','approved','rejected') NOT NULL,
 created_at DATETIME(6) NOT NULL, closed_at DATETIME(6), closed_by BIGINT UNSIGNED, close_note TEXT NOT NULL,
 open_term_id INT UNSIGNED GENERATED ALWAYS AS (IF(status='open',term_id,NULL)) VIRTUAL,
 UNIQUE KEY uq_open_ballot(open_term_id),
 INDEX ix_ballot_term(term_id,id), INDEX ix_ballot_queue(status,created_at DESC,id DESC),
 FOREIGN KEY(term_id) REFERENCES terms(id), FOREIGN KEY(creator_id) REFERENCES users(id),
 FOREIGN KEY(closed_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS votes (
 ballot_id BIGINT UNSIGNED NOT NULL, user_id BIGINT UNSIGNED NOT NULL,
 choice ENUM('remove','keep') NOT NULL, updated_at DATETIME(6) NOT NULL,
 PRIMARY KEY(ballot_id,user_id), FOREIGN KEY(ballot_id) REFERENCES ballots(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS audit (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, actor_id BIGINT UNSIGNED,
 action VARCHAR(80) NOT NULL, term_id INT UNSIGNED, object_id BIGINT UNSIGNED,
 detail_json JSON NOT NULL, created_at DATETIME(6) NOT NULL,
 INDEX ix_audit_term(term_id,id),
 FOREIGN KEY(actor_id) REFERENCES users(id), FOREIGN KEY(term_id) REFERENCES terms(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS login_failures (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, username_key VARCHAR(256) NOT NULL,
 source_key VARCHAR(255) NOT NULL, failed_at BIGINT UNSIGNED NOT NULL,
 INDEX ix_failures_pair(username_key,source_key,failed_at), INDEX ix_failures_expiry(failed_at)
) ENGINE=InnoDB;
