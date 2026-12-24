# 数知 Wiki 词条共创平台

按老师确认的下一阶段范围实现的全栈系统。词条来自《数据库与大数据名词》20261018 版 Excel。Excel 序号是稳定标识，同名词条分别保留。页面不包含旧版专题示例、知识图谱和 Agent Skill。

## 当前能力

- 1,682 条原表词目、14 个原表大类和 127 个中间类。首页以白底矩阵逐层显示大类、中间类和词条，矩形面积随在目录中的词条数量变化。
- 每条词目保留名词表的一级大类，在大类内分入一个主题。主题范围和归类依据见[分类说明](分类说明.md)，可按原表序号筛选[术语归类复核表](术语归类复核表.csv)。
- 按中文名、英文名、别名、定义、序号、分类和定义缺失状态检索。
- 进入主题后，列表搜索和定义筛选均保留当前主题。可从分类下拉菜单切换到其他大类或全部词条，页顶搜索框始终查全库。
- 词条页可返回所属主题。本次复核的 13 条词目可以在词条信息中展开“归类依据”。
- 词条原文阅读、内联修订申请、修改前后对照和修订理由。
- 多人可查看共享申请。审定者可通过、退回或拒绝。发布前不会覆盖现行定义。
- 修订讨论默认展示所有成员的待审定申请。选择“我提交的”和“全部状态”可查个人记录，有退回稿时可直接点“待我修改”。
- 同一词条可以并行提交多个观点。旧版本修订在并行申请获批后会被识别为过期。
- 原 Excel 内容、编写信息、修订意见、审定意见和红字标记保留在版本历史的导入记录中。
- 编写者、审定者和管理员都可以发起删除提议、投票或改票。只有管理员能确认删除或确认保留，处理时须填写理由。得票数仅供参考。
- 邀请制账号、编写者和审定者角色、管理员邀请与账号停用、审计事件及持久数据库。
- 参考文献已补齐至 1,682 条词目，并保留逐条来源文本。全部 1,682 条词目已补充至少一个官方、出版商或 DOI URL，链接核验记录见 `research/reference_completion_report_20261224.md`。版本核验记录见 [standard_version_audit_20261224](research/standard_version_audit_20261224.md)，逐条证据记录见 `research/reference_evidence.jsonl`。

## 怎样处理一份修订

作者提交后，申请进入“待审定”。其他审定者或管理员对照原文和建议稿，选择一个结果，填写至少 3 个字的意见，再点击确认。任何人都不能审定自己的申请。

|审定结果|什么时候选|接下来发生什么|
|---|---|---|
|通过并发布|内容准确，可以直接使用|正文更新，版本号加一，其他依赖旧版本的待审稿和待修改稿失效|
|退回修改|仍希望作者补充材料或修正内容|稿件进入“待作者修改”。请写明要改哪里，原作者可以接着改|
|拒绝本次申请|不采纳此次建议，结束讨论|申请标为“已拒绝”，记录和意见保留。如有新依据，可另提申请|

例如，作者建议把英文词填入“其他名称”。如果缺少作为别名的出处，可退回并要求补充来源。如果核实它只是英文正称，且没有作为别名收录的依据，可拒绝本次申请。

作者从“待我修改”点“继续修改”，可看到上次退回意见和建议稿，预览时可更新原修订理由。重新提交后，新稿进入“待审定”，旧稿标为“已重新提交”。两份记录通过修订编号关联。修订编号用于跟踪申请，只有通过并发布才会产生词条新版本。

若词条在修改期间已有新版，原稿保留，作者需要核对最新正文后另提申请。移出目录的词条不能再提交修订。

## 参考文献核验说明

当前目录 1,682 条词目均至少有一条参考文献，包含原表已有引用和本次补充的公开资料。全部词目均带有至少一个可点击的官方、出版商或 DOI URL。“量质融合管理”已补充高等教育出版社官方图书页，并保留中文图书的完整书目信息。参考文献中的“版本核验”行用于区分历史出处、现行标准和已发布但尚未实施的标准，不会自动改写词条正文。对没有定义的“phantom predicate”，暂引用数据库教材中 predicate read 与 phantom phenomenon 的直接说明，并明确标注术语标签仍需专家确认。

## 查看审定通知

从 v2.4 起，通过、退回和拒绝都会给原提交人发一条站内通知。登录后右上角铃铛显示未读数，前台页面每 15 秒检查一次。收到新结果时可点“查看修订”，也可以打开铃铛，选择对应的通知。页面会定位到词条中的那份修订，突出显示审定意见所在的卡片并标记已读。有未提交的编辑或审定意见时，通知链接会另开页面。

铃铛优先显示未读，最多列出 20 条，打开一条后会补入下一条。旧版历史记录和完整的修订清单可从“查看我提交的全部修订”进入。升级前已处理的申请不重复提醒。

## 已有 MySQL 站点升级中间分类（v2.4）

新建空库直接导入新版分类。已有 v2.2 或 v2.3 标准分类的站点，在 community 目录用原站点的 .env 配置，先运行以下两条命令，再启动新版网站。启动时自动创建审定通知表。

    .\.venv\Scripts\python.exe backup_mysql.py
    .\.venv\Scripts\python.exe upgrade_classification.py

升级脚本在同一个事务内检查全部大类归属，更新主题和复核记录。已升级的库重复执行不会改动数据。自行调整过分类的站点会停止升级，避免覆盖本地调整。

## 本机启动

需要 Python 3.11 或更高版本及 MySQL 8。项目在 Python 3.12 和 MySQL 8.0.43 上通过测试。表结构和查询计划见 [MySQL 数据库设计](MySQL数据库设计.md)。

在 community 目录打开 PowerShell。首次配置时执行以下命令，保留已有的 .env 和虚拟环境。

    if (-not (Test-Path .env)) { Copy-Item .env.example .env }
    if (-not (Test-Path .venv)) { py -3.12 -m venv .venv }
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

新安装请设置随机 SESSION_SECRET、管理员账号和密码。本机 HTTP 访问时设置 COOKIE_SECURE=false。已迁移的站点沿用原密钥与管理员配置。

### 使用本机 MySQL 系统服务

如果已在本机 3306 端口的 MySQL 服务中配置好 wiki 库和项目账号，且 .env 已填写 MYSQL_HOST、MYSQL_PORT、MYSQL_DATABASE、MYSQL_USER、MYSQL_PASSWORD，只需在 community 目录启动网站。

    .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --env-file .env

应用使用项目专用账号。请勿将本机 .env 发送给其他人。系统服务已运行时，日常使用无需启动 3318 实例。

### 可选的本机独立 MySQL 实例

若使用安装在本机的 mysqld 程序，请确认它在 PATH 中，保持 .env 中的 MYSQL_HOST 为空。第一个终端执行以下命令并保持运行，已有实例在运行时跳过本步。

    .\.venv\Scripts\python.exe local_mysql.py

独立实例只监听 127.0.0.1 的 3318 端口。数据、首次生成的本地凭据和日志在 data/mysql-local 下，限制目录访问权限，不要外发。它和系统 3306 端口的实例分开。此启动器只用于本地开发。

如需连接现有 MySQL 服务，可省略启动器，预先建立空的 utf8mb4 数据库并配置 MYSQL_HOST、MYSQL_PORT、MYSQL_DATABASE、MYSQL_USER、MYSQL_PASSWORD。应用需要该库的 SELECT、INSERT、UPDATE、DELETE、CREATE 和 REFERENCES 权限。

### 从旧版迁移

仅在已有 SQLite 且尚未迁移时执行。暂停旧应用写入，在第二个终端执行以下命令。空库启动前先完成迁移。

    .\.venv\Scripts\python.exe backup_db.py data/wiki.sqlite3 backups
    .\.venv\Scripts\python.exe migrate_sqlite.py data/wiki.sqlite3

脚本拒绝向已含记录的库追加迁移数据。原 SQLite 和快照保留。切换后的新增修订只进入 MySQL，若要回退需先核对切换后产生的记录。

### 启动网站

第二个终端在 community 目录运行以下命令。新安装在空库中自动建表和导入，已有数据会保留。

    .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --env-file .env

浏览器访问 http://127.0.0.1:8000。管理员在右上角“账号与邀请管理”生成七天内有效的一次性邀请码。请通过课题组认可的渠道交付。

### 邀请码列表

管理员可按未使用、已使用、已过期筛选，点击“刷新”同步最新注册结果。每页显示 10 条，最新生成的排在前面。列表显示角色、创建人、生成与到期时间，以及成功注册的使用人和时间。日期按浏览器所在时区展示。注册成功的记录会一直归入已使用。

管理员列表直接显示完整邀请码。未使用且有效的码可在对应行复制。旧版记录只保存校验摘要，仍可核验原码和查看状态，无法回显旧码或推断此前未记录的使用人。未使用的旧码可点击“生成同角色新码”另发一份，原码仍可用至注册或到期。需要审定权限时请选择“审定者”角色。

首次启动新版会自动创建 invite_details 并补齐旧记录编号。服务使用 SESSION_SECRET 派生独立的加密密钥。请将配置和数据库分开安全备份。更换 SESSION_SECRET 后，旧密钥加密的原码无法再次显示，已分发且有效的码仍能注册。

## 服务器部署

Compose 使用 MySQL 8.4、应用和 Caddy 三个服务。只有 Caddy 对外提供 HTTP 和 HTTPS，MySQL 的数据持久化到 mysql-data 卷。正式部署尚未验证。

1. 将部署包中的 community 放到服务器，配置域名和 DNS，设置 .env 的 WIKI_DOMAIN、SESSION_SECRET、ADMIN_USERNAME、ADMIN_PASSWORD、MYSQL_PASSWORD 和 COOKIE_SECURE=true。Compose 自动为应用指定库地址 db 和端口 3306。
2. 执行 docker compose up -d --wait db。若要迁入原数据，先将备份恢复到空库。仅新建站点跳过恢复步骤。部署压缩包没有本地账号、已提交修订和数据库备份。
3. 执行 docker compose up -d --build，用 docker compose ps 检查服务。对外开放 80 和 443 端口。
4. 定期备份并在隔离空库中验证恢复。数据和备份均应限制访问，不随代码包外发。

本机安装了 mysqldump 时，可执行以下命令生成 backups 目录下的 MySQL 逻辑备份。

    .\.venv\Scripts\python.exe backup_mysql.py

服务器在 Linux shell 中使用下列命令备份。恢复命令仅用于新的空目标库，避免覆盖已有数据。

    docker compose exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --single-transaction --quick --no-tablespaces --skip-triggers --set-gtid-purged=OFF -u "$MYSQL_USER" "$MYSQL_DATABASE"' > wiki.sql
    docker compose exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE"' < wiki.sql

## 数据与治理边界

- catalog.json 以提供的工作簿为基础，并补充了本次核验的公开参考文献。数据库中的 term_sources 仍保留原 Excel 快照，后续启动不会覆盖数据库中的修订。
- 当前共有 1,682 条记录，其中 172 条定义为空；相同中文名称仍按 Excel 序号区分。平台不提供新增词条接口。
- 对已发布词条的更改必须经审定。不同教师的待审意见对登录成员可见。
- 删除是软删除。历史版本、投票和审计记录保留。
- 版本 1 历史保留 Excel 原始类型、编写者、修订意见、审定者、审定意见与红字标记。
- 本实现提供站内审定通知，暂未接入邮件、短信、身份提供商、密码找回或多人在线编辑器。
- 当前数据库使用 MySQL InnoDB。开始正式部署前应确认并发规模、备份策略、数据保留期、隐私告知、密码重置和管理员交接要求。

## 检查

在 community 目录下安装测试依赖。浏览器脚本默认使用 Windows 标准安装路径下的 Chrome。测试需要先运行 local_mysql.py。每次测试在该实例上创建独立的临时 MySQL 库，退出时清理。

    .\.venv\Scripts\python.exe -m pip install httpx requests playwright
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe tests/smoke_browser.py

具体测试场景和限制见 QA.md。

覆盖 Excel 目录核验、角色权限、并行修订、审批发布、过期修订、原始版本历史、重新提交、删除投票和跨站点请求拒绝。
