# 数知 Wiki · MySQL 数据库设计

业务表以第三范式（3NF）为目标。数据库用 InnoDB、utf8mb4 和 UTC 时间，主键和外键列的类型、长度与符号一致。物理字段、类型、可空性、约束和索引以 [schema.sql](schema.sql) 为准。

## 一条词目怎样存

以 #1341 高质量数据集为例，词条只记录主题 104 的编号。主题表把 104 映射到“数据质量控制”，再沿类别码 07.02.05 得到“大数据治理”，沿分支码 07.02 得到“大数据”。主题名称只维护一份。原表序号是稳定主键，中文名允许重名。

- 第一范式要求每个字段有明确的单一取值。参考文献按原始行序号保存，修订意见按字段记录。原表别名保留整段编写者文本，目前没有独立的别名实体或同义词断言，避免按逗号误拆名称。
- 第二范式要求非键属性依赖完整的候选键。投票选择由“表决编号、用户编号”共同确定。文献行文本由“词目编号、行号”共同确定。
- 第三范式消除非键属性之间的传递依赖。词条不重复存分支、大类或主题名，修订通过不同用户外键指向提交人和审定者。原表作者按来源保留，与社区账号分开。
- 物理层有意保留原表快照和修订时的字段值，用于追溯历史。同一次修订会保存当时五个字段的原值，便于独立重建对照。数据库生成列支持索引和唯一约束。没有对全部存档和 JSON 文档做严格范式证明。

## 数据字典

| 表 | 主键 | 其他字段及含义 |
| --- | --- | --- |
| branches | code | name 为学科分支名称 |
| categories | code | branch_code 指向分支，name 为大类名 |
| topics | id | category_code、topic_key、name、scope、kind、sort_order 分别记录所属大类、稳定代号、名称、范围、性质和顺序。kind 区分主题与待确认组 |
| terms | id | topic_id、name、english、aliases、definition、active、version、updated_at、missing_definition 分别记录主题、中文名、英文名、别名原文、定义、目录可见状态、当前版本、更新时间及自动生成的缺定义标记 |
| term_sources | term_id | source_row 唯一定位原表行，source_json 保存导入原文、编写与审定意见及红字标记 |
| term_references | term_id + line_no | content 为参考文献的单行文本。允许空行并按行号拼回全文 |
| classification_reviews | term_id | reason 记录分类疑点，suggestion 记录建议归属或需核实的问题 |
| users | id | username 唯一，display_name、role、password_hash、active、created_at 记录显示名、角色、口令校验值、启用状态和创建时间 |
| sessions | token_hash | user_id、expires_at、created_at 记录账号、失效时间和建立时间 |
| invites | code_hash | role、created_by、expires_at、used_at、created_at 记录邀请角色、发起人、到期时间、使用时间和创建时间 |
| invite_details | id | code_hash 唯一关联 invites。code_hint 保存末六位，encrypted_code 保存加密原码，used_by 关联注册用户。旧记录缺失的信息保留为空 |
| revisions | id | term_id、author_id、base_version、reason、status、reviewer_id、reviewer_note、created_at、decided_at、parent_revision_id 记录申请、审定及退回重提链路 |
| revision_notifications | revision_id | 每次审定在同一事务中写入一条通知。read_at 为空表示未读。收件人为修订的 author_id，审定结果、意见和时间取自 revisions |
| revision_fields | revision_id + field_name | old_value 为原值。new_value 为 NULL 表示未修改，空字符串表示主动清空 |
| ballots | id | term_id、creator_id、reason、status、created_at、closed_at、closed_by、close_note 记录表决过程。open_term_id 仅在表决进行时有值 |
| votes | ballot_id + user_id | choice 为删除或保留，updated_at 为最后投票时间，改票更新同一行 |
| audit | id | actor_id、action、term_id、object_id、detail_json、created_at 记录动作和上下文。object_id 的含义取决于动作 |
| login_failures | id | username_key、source_key、failed_at 用于按账号和来源统计近期失败次数 |

会话和邀请码的 expires_at 以及登录失败的 failed_at 沿用 Unix 秒。其余时间是 UTC DATETIME(6)。表决与修订采用状态流转，移出目录保留历史。并行审定时先锁定词条，再检查申请状态和基准版本，同一版本只能成功发布一份修订。

## 性能验证

本机 MySQL 8.0.43，1,682 条词目。使用 EXPLAIN 核对应用的查询，优化器会随数据分布和版本变化重新选择计划。

| 查询 | 实际选用的索引 | 作用 |
| --- | --- | --- |
| 主题 104，按序号分页 | ix_topic_active_id (topic_id, active, id) | 先确定主题和有效状态，按序号读取 |
| 待补定义 | ix_active_missing_id (active, missing_definition, id) | 筛选 172 个空定义词条，避免反复读取长文本做判断 |
| 待审队列 | ix_queue (status, created_at DESC, id DESC) | 依状态和最新提交顺序读取 |
| 精确查找 #1341 | terms 主键 | 直接按稳定编号定位 |

普通非空列表在每页 1、50、100 条时均发出 6 条业务 SQL，分别是计数、取页、批量读取文献、待审数、投票和大类计数。主题列表另外读取主题和复核提示。原表 JSON 仅在详情或历史查询中读取。查询次数与端到端延迟是不同指标，未据此估算提速倍数。

中文、英文和别名的任意子串搜索保留原有检索体验，仍可能扫描候选行。输入 # 加原表序号可用主键精确查找。当前数据量无需引入额外检索服务。后续若检索成为瓶颈，可用实际查询验证 MySQL ngram 全文索引的召回率和延迟，尤其要验证单字、缩写和混合中英文查询。

## 初始化与迁移

空库用 catalog.json 和 expert_hierarchy.json 初始化。此后矩阵和词条归类从 MySQL 读取。更新分类文件不会直接覆盖库中的分类关系。变更已上线的分类时应在受控事务中更新对应的主题、词条归属和复核记录。

迁移程序用只读方式打开 SQLite，在一致快照中校验完整性和外键，要求目标业务表为空。MySQL 建表会隐式提交，数据写入和核对单独放在一个事务中。程序校验原业务表行数、逐条正文和原表快照、参考文献及修订前后字段。失败时保留原文件，数据事务回滚，已创建的空表可以继续使用。正式切换时先暂停旧应用写入，避免两套库分别产生新记录。
