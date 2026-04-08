# Hyper-RAG 轻量级实验持续观测平台设计方案

## 1. 文档信息

- 文档版本: v0.2
- 文档状态: 设计已审批，进入阶段化实施规划
- 适用范围: 基于当前 `web-ui` 的增量改造
- 设计目标: 在不引入数据库、不显著增加系统复杂度的前提下，为《基于知识图谱的 RAG》毕业设计提供一套可视化、可追踪、可暂停、可恢复的端到端实验流水线平台
- 审批结论: 核心设计决策全部通过

## 2. 背景与目标

当前仓库已经具备以下能力：

- `hyperrag/` 提供核心 RAG 与 Hypergraph 检索能力
- `reproduce/` 提供论文实验复现脚本
- `evaluate/` 提供评分制与选择制评估脚本
- `web-ui/` 提供文件管理、问答、图谱展示、数据库查看等界面能力

但现状仍存在几个问题：

- 论文复现流程是脚本式的，用户难以理解每一步具体发生了什么
- 中间产物分散在文件系统中，不利于统一查看
- 运行状态、失败位置、耗时、token 消耗、成本估计等信息不可持续观测
- 用户难以对问题生成、回答生成、评估结果进行逐步确认和人工干预

本方案的目标不是构建一个重型 MLOps 平台，而是在当前项目基础上快速搭建一套轻量级实验持续观测平台，风格类似简化版 CI/CD Pipeline。

## 3. 设计原则

### 3.1 核心原则

1. 轻量优先
   不引入 MySQL、PostgreSQL、Redis、Celery 等重型依赖。

2. 复用优先
   最大程度复用现有 `web-ui/backend/main.py`、`file_manager.py`、`reproduce/`、`evaluate/` 的逻辑。

3. 可观测优先
   比起追求全自动，更重视让用户看清楚每一步的输入、输出、状态、耗时、指标与错误。

4. 可暂停与可恢复
   允许批次执行、人工审批、失败重试、从断点继续运行。

5. 小数据集优先
   假设使用场景是本科毕设、小规模实验和论文演示，不追求高并发。

6. 高成本阶段必须批次化
   凡是涉及长时间 LLM 调用、Embedding、批量 insert、长时间评估的阶段，都不允许只提供“一次性执行到底”的模式，必须支持批次执行、断点恢复和局部重跑。

### 3.2 明确不做

以下能力本阶段不纳入：

- 多用户权限系统
- 复杂任务调度集群
- 外部数据库和消息队列
- 分布式并发执行
- 通用 AutoML 或参数搜索平台
- 完整企业级审计体系

## 4. 平台定位

建议把该能力定位为：

**Hyper-RAG 实验持续观测平台**

它不是单纯的“按钮化脚本启动器”，而是一个能够展示实验端到端过程、保存中间工件、支持人工审批和结果对比的轻量流水线平台。

类比 CI/CD：

- `Dataset` 类似源码仓库或输入工件
- `Run` 类似一次流水线执行
- `Stage` 类似流水线阶段
- `Job/Batch` 类似阶段内的批处理任务
- `Artifact` 类似构建产物
- `Metrics` 类似构建日志和监控指标
- `Manual Gate` 类似人工审批节点

## 5. 设计范围

### 5.1 V1 范围

V1 只做最有价值、最能展示实验过程的部分：

1. 数据集管理
2. 流水线运行与状态展示
3. 中间产物查看
4. 批次执行与人工继续
5. 关键指标采集与展示
6. 评分评估和选择评估结果展示

### 5.2 支持两种工作模式

为了避免“论文复现”和“原始文档实验”混在一起，平台建议明确分成两种模式。

#### A. 复现模式

面向现有 `reproduce/` 流程，强调和论文脚本一致：

- 输入: 已接近论文格式的数据集，尤其是 `jsonl` 中带 `context` 字段的样本
- 输出: `Step_0`、`Step_1`、`Step_2`、`Step_3`、`Eval` 的完整产物和指标

#### B. 实验模式

面向用户上传的原始文档：

- 输入: `txt`、`md`、`pdf`、`docx`
- 输出: 统一标准化为平台内部 `jsonl` 结构，再进入后续流程

### 5.3 建议的 V1 收敛策略

为了控制毕设开发量，建议 V1 优先做好复现模式，同时保留实验模式的最小入口：

- 复现模式: 完整做
- 实验模式: 只实现“原始文件解析为统一 `jsonl` context 集合”，不做复杂标注和高级清洗

## 6. 用户核心流程

### 6.1 主流程

1. 创建或导入一个数据集
2. 选择实验模板
3. 配置运行参数
4. 启动流水线
5. 查看每个阶段的状态、日志和中间产物
6. 在需要时点击“继续下一批”或“审批通过”
7. 查看问题、回答、评估结果和指标图表
8. 导出实验报告

### 6.2 最终用户感知到的阶段名称

虽然底层仍可映射到 `Step_0 ~ Step_3`，但 UI 建议用业务语言展示：

1. 数据集导入
2. 数据规范化
3. Context 去重
4. 知识库构建
5. 问题生成
6. 回答生成
7. 评分评估
8. 选择评估
9. 结果汇总

## 7. 核心对象模型

### 7.1 Dataset

表示一个数据集。

建议字段：

- `dataset_id`
- `name`
- `mode`: `reproduce` 或 `experiment`
- `source_type`: `jsonl`、`txt`、`pdf`、`docx`、`mixed`
- `description`
- `created_at`
- `updated_at`
- `status`
- `tags`
- `file_count`
- `raw_size_bytes`

### 7.2 PipelineTemplate

表示实验模板。

建议初始内置两个模板：

- `paper_reproduce`
- `custom_experiment`

字段：

- `template_id`
- `name`
- `description`
- `stages`
- `default_config`

### 7.3 ExperimentRun

表示一次实验运行实例。

建议字段：

- `run_id`
- `dataset_id`
- `template_id`
- `name`
- `status`
- `created_at`
- `started_at`
- `ended_at`
- `current_stage`
- `config_snapshot`
- `summary`

### 7.4 RunStage

表示 run 中的一个阶段。

建议字段：

- `stage_id`
- `stage_name`
- `mapped_step`
- `status`
- `mode`: `auto` 或 `manual`
- `started_at`
- `ended_at`
- `duration_ms`
- `progress`
- `batch_total`
- `batch_done`
- `allow_resume`
- `allow_rerun`
- `error_message`
- `artifact_ids`
- `metrics`

### 7.5 Artifact

表示阶段产物。

建议字段：

- `artifact_id`
- `run_id`
- `stage_id`
- `artifact_type`
- `name`
- `path`
- `size_bytes`
- `previewable`
- `created_at`

### 7.6 MetricSnapshot

表示阶段级指标快照。

建议字段：

- `run_id`
- `stage_id`
- `duration_ms`
- `avg_batch_duration_ms`
- `llm_input_tokens`
- `llm_output_tokens`
- `embedding_tokens`
- `estimated_cost`
- `success_count`
- `failed_count`
- `cache_hit_count`
- `entity_count`
- `hyperedge_count`
- `question_count`
- `response_count`

## 8. 状态机设计

### 8.1 Run 状态

- `PENDING`
- `RUNNING`
- `WAITING_APPROVAL`
- `PAUSED`
- `SUCCESS`
- `FAILED`
- `CANCELLED`

### 8.2 Stage 状态

- `PENDING`
- `RUNNING`
- `WAITING_APPROVAL`
- `PAUSED`
- `SUCCESS`
- `FAILED`
- `SKIPPED`

### 8.3 典型流转

自动阶段：

`PENDING -> RUNNING -> SUCCESS/FAILED`

人工审批阶段：

`PENDING -> RUNNING -> WAITING_APPROVAL -> RUNNING -> SUCCESS/FAILED`

批次执行阶段：

`PENDING -> RUNNING -> PAUSED -> RUNNING -> PAUSED -> ... -> SUCCESS`

## 9. JSON 存储设计

本方案不引入数据库，采用目录 + JSON 文件的方式持久化。

### 9.1 建议目录结构

```text
web-ui/backend/experiment_data/
  datasets/
    {dataset_id}/
      dataset.json
      raw/
      normalized/
      contexts/
      uploads/
  runs/
    {run_id}/
      run.json
      logs.jsonl
      stages/
        01_dataset_import.json
        02_normalization.json
        03_step0_context_dedup.json
        04_step1_kg_build.json
        05_step2_question_gen.json
        06_step3_answer_gen.json
        07_eval_scoring.json
        08_eval_selection.json
      artifacts/
        questions.json
        questions_ref.json
        hyper_responses.json
        naive_responses.json
        scoring_eval.json
        selection_eval.json
```

### 9.2 示例 `run.json`

```json
{
  "run_id": "run_20260407_001",
  "dataset_id": "dataset_neuro_001",
  "template_id": "paper_reproduce",
  "name": "Neurology 2-stage baseline run",
  "status": "RUNNING",
  "current_stage": "05_step2_question_gen",
  "created_at": "2026-04-07T15:00:00+08:00",
  "started_at": "2026-04-07T15:02:00+08:00",
  "ended_at": null,
  "config_snapshot": {
    "question_stage": 2,
    "question_target_count": 100,
    "question_batch_size": 20,
    "answer_modes": ["hyper", "hyper-lite", "naive"],
    "auto_continue": false,
    "top_k": 60,
    "llm_model": "gpt-4o-mini",
    "embedding_model": "text-embedding-3-small"
  }
}
```

### 9.3 设计理由

- 可直接用文件系统查看与调试
- 便于毕设演示和手工核查
- 数据量小的情况下实现成本最低
- 便于后续导出和归档

## 10. 流水线阶段设计

### 10.1 阶段总览

| 阶段名 | 底层映射 | 是否批次 | 是否人工审批 | 主要产物 |
|---|---|---:|---:|---|
| 数据集导入 | 新增 | 否 | 否 | 原始文件、dataset.json |
| 数据规范化 | 新增 | 可选 | 否 | 标准化 `jsonl` |
| Context 去重 | `Step_0` | 否 | 否 | `*_unique_contexts.json` |
| 知识库构建 | `Step_1_Batched`（新扩展） | 是 | 是 | HypergraphDB、向量库、批次日志 |
| 问题生成 | `Step_2_Batched` | 是 | 是 | `questions.json`、`questions_ref.json` |
| 回答生成 | `Step_3_Batched` | 是 | 是 | 各模式回答结果 |
| 评分评估 | `evaluate_by_scoring.py` 或 `Eval_Scoring_Batched` | 可选 | 可选 | 评分 JSON、汇总指标 |
| 选择评估 | `evaluate_by_selection.py` 或 `Eval_Selection_Batched` | 可选 | 可选 | 选择制 JSON、胜率矩阵 |
| 结果汇总 | 新增 | 否 | 否 | run summary/report |

### 10.2 数据集导入

目标：

- 上传文件并归档到数据集目录
- 形成数据集元信息

支持输入：

- `jsonl`
- `txt`
- `md`
- `pdf`
- `docx`

输出：

- `dataset.json`
- 原始文件归档
- 文件摘要信息

### 10.3 数据规范化

目标：

- 将不同格式输入统一转换为平台标准 `jsonl`

建议的平台内部统一 schema：

```json
{
  "source_id": "doc_001",
  "context": "文本内容",
  "meta": {
    "filename": "xxx.pdf",
    "page": 1,
    "dataset_id": "dataset_xxx"
  }
}
```

说明：

- 对于复现模式，如果输入已是论文格式 `jsonl`，可直接跳过此阶段
- 对于实验模式，先做到“文本解析 + context 落盘”，不做复杂清洗

### 10.4 Context 去重

对应现有 `reproduce/Step_0.py`。

目标：

- 从标准化后的数据中提取唯一 `context`

输出：

- `*_unique_contexts.json`
- context 总数
- 去重后数量
- 去重比例

### 10.5 知识库构建

不应再简单等同于现有 `reproduce/Step_1.py` 的一次性执行。

平台侧应扩展为新的可恢复批次化 `Step_1_Batched` 执行器。

目标：

- 构建 Hyper-RAG 所需的 chunk、实体、关系、超图、向量库
- 避免大批量 insert 时因为中断而从头再来
- 将高成本的 LLM 抽取和 embedding 写入过程拆成可恢复的批次任务

建议的批次单元：

- 按 context 条数分批
- 或按标准化文档条数分批
- 或按预估 token 数分批

建议的底层拆分：

- `step1_prepare_batches(...)`
- `step1_build_hyperrag_batch(...)`
- `step1_finalize_indexes(...)`

每个 batch 完成后应记录：

- `batch_id`
- `input_item_range`
- `processed_count`
- `success_count`
- `failed_count`
- `duration_ms`
- `llm_input_tokens`
- `llm_output_tokens`
- `embedding_tokens`
- `checkpoint_path`

恢复策略：

- 默认从最后一个成功 batch 继续
- 支持仅重跑失败 batch
- 支持从指定 batch 重新开始
- 支持构建阶段中途暂停

说明：

- 这里的“知识库构建”仍然是一个业务阶段
- 但底层实现不再是单次 `rag.insert(...)` 全量执行
- 而是平台自定义的增量式批次构建流程

输出：

- `kv_store_full_docs.json`
- `kv_store_text_chunks.json`
- `vdb_entities.json`
- `vdb_relationships.json`
- `vdb_chunks.json`
- `hypergraph_chunk_entity_relation.hgdb`

可观测指标：

- 总 batch 数
- 已完成 batch 数
- chunk 数
- 实体数
- 低阶超边数
- 高阶超边数
- 构建总耗时
- 平均每 batch 耗时
- 平均每 chunk 耗时
- LLM/Embedding token 估算

### 10.6 问题生成

对应现有 `reproduce/Step_2_extract_question.py`，但平台实现也必须采用可恢复的批次执行器。

这是最适合做批次执行和人工审批的阶段。

设计建议：

- 支持设置目标问题数
- 支持设置批次大小，如每批 20 条
- 每批完成后可自动继续或等待人工审批

批次级状态展示：

- 已完成问题数
- 当前批次号
- 成功数
- 失败数
- 平均每题耗时

产物：

- `questions.json`
- `questions_ref.json`
- 批次日志

恢复策略：

- 从最后一个成功 batch 继续
- 仅重跑失败问题
- 允许用户在任意批次结束后审批继续

### 10.7 回答生成

对应现有 `reproduce/Step_3_response_question.py`，但平台实现也必须采用可恢复的批次执行器。

设计建议：

- 支持多 mode 并行或串行运行
- 初始建议优先支持：
  - `hyper`
  - `hyper-lite`
  - `naive`
  - `llm`

每个 mode 分开保存产物：

- `responses_hyper.json`
- `responses_hyper_lite.json`
- `responses_naive.json`
- `responses_llm.json`

可观测能力：

- 问题级进度
- mode 级进度
- batch 级进度
- 平均每题耗时
- 失败题列表
- token 消耗

恢复策略：

- 从最后一个成功 batch 继续
- 支持按 mode 单独恢复
- 支持仅重跑失败问题

### 10.8 评分评估

对应现有 `evaluate/evaluate_by_scoring.py`。

输出：

- 逐题评分 JSON
- 各指标平均分

建议展示方式：

- 总览卡片
- 雷达图
- 指标均值表
- 单题详情

### 10.9 选择评估

对应现有 `evaluate/evaluate_by_selection.py`。

输出：

- 各模式对比结果
- 胜率统计

建议展示方式：

- 胜率表
- 模式对模式矩阵
- 单题对比详情

## 11. 批次执行与人工审批设计

### 11.1 为什么采用批次而不是百分比

前端可以显示百分比，但后端应该按批次驱动，理由如下：

- 百分比不利于断点恢复
- 批次更适合失败重试
- 批次更利于保存中间产物

### 11.2 批次配置建议

- 知识库构建阶段:
  - `build_batch_size`
  - `build_batch_strategy`: `by_count` / `by_token`
  - `build_auto_continue`
  - `build_resume_from_last_checkpoint`

- 问题生成阶段:
  - `question_target_count`
  - `question_batch_size`
  - `auto_continue`

- 回答生成阶段:
  - `response_batch_size`
  - `selected_modes`
  - `auto_continue`

- 评估阶段:
  - `eval_batch_size`
  - `eval_auto_continue`
  - `eval_only_failed_items`

### 11.3 长耗时阶段的统一规则

以下类型的阶段一律按“可批次化阶段”设计：

- 大批量 `insert`
- 大批量 LLM 问题生成
- 大批量回答生成
- 大批量评分评估
- 大批量两两比较评估

统一要求：

1. 必须定义 batch 单元
2. 必须写入 batch 级 checkpoint
3. 必须支持从最后成功 batch 恢复
4. 必须支持仅重跑失败项或失败 batch
5. 必须在 UI 中展示 batch 进度和 batch 日志

### 11.4 审批点设计

平台支持以下审批模式：

1. 自动连续执行
2. 每一批完成后人工继续
3. 每一阶段完成后人工继续

典型按钮：

- `开始运行`
- `暂停`
- `继续下一批`
- `继续全部`
- `从当前阶段重跑`
- `仅重跑失败项`

## 12. 指标采集设计

### 12.1 V1 必做指标

- 阶段总耗时
- 阶段平均耗时
- 批次耗时
- 样本处理数
- 成功数 / 失败数
- LLM 输入 token
- LLM 输出 token
- embedding token
- 预估成本

### 12.2 Hyper-RAG 特有指标

- context 数
- chunk 数
- 实体数
- 低阶超边数
- 高阶超边数
- 每个问题检索到的实体数
- 每个问题检索到的超边数
- 每个问题检索到的文本块数

### 12.3 采集方式

由于当前 `hyperrag/llm.py` 并未统一暴露 usage 统计，V1 建议采用两级策略：

1. 若模型接口返回 usage，则优先真实记录
2. 若未返回 usage，则使用 `tiktoken` 基于 prompt/response 做估算

embedding token 也采用估算方式。

### 12.4 成本估算

V1 只做估算，不追求财务级精度。

成本估算依赖：

- 模型单价配置
- 输入 token 数
- 输出 token 数
- embedding token 数

建议将模型价格配置保存在：

- `web-ui/backend/settings.json`

## 13. 前端信息架构设计

### 13.1 总体策略

沿用现有 `web-ui` 的左侧边栏导航结构，不改为顶部导航。

在现有左侧边栏中新增一个主导航分组：

- `实验平台`

建议初始页面结构：

1. `实验总览`
2. `数据集管理`
3. `运行列表`
4. `运行详情`
5. `结果对比`

### 13.2 页面说明

#### A. 实验总览页

展示：

- 数据集总数
- 运行总数
- 成功运行数
- 最近一次运行
- 最近失败原因
- 关键指标趋势

#### B. 数据集管理页

展示：

- 数据集列表
- 文件列表
- 数据集模式
- 数据规范化状态
- context 数量

操作：

- 创建数据集
- 上传文件
- 导入已有 `jsonl`
- 查看原始文件与标准化结果

#### C. 运行列表页

展示：

- 每个 run 的状态
- 当前阶段
- 启动时间
- 总耗时
- 数据集
- 模板

操作：

- 新建运行
- 复制配置
- 查看详情
- 继续运行
- 重跑

#### D. 运行详情页

这是平台核心页面。

分为 4 个区域：

1. 顶部摘要
2. 流水线阶段条
3. 阶段详情面板
4. 工件与指标面板

运行详情页应支持：

- 查看各阶段状态
- 查看当前日志
- 查看错误信息
- 查看批次进度
- 查看中间产物
- 审批继续

#### E. 结果对比页

展示：

- 同一问题下不同 mode 回答并排对比
- 评分制指标对比
- 选择制胜率对比

### 13.3 低保真线框图

以下线框图仅用于说明页面布局和信息优先级，不代表最终视觉稿。

#### A. 导航与页面关系图

```mermaid
flowchart TD
    A["实验平台"] --> B["实验总览"]
    A --> C["数据集管理"]
    A --> D["运行列表"]
    D --> E["运行详情"]
    E --> F["阶段日志 / 工件预览 / 指标图表"]
    A --> G["结果对比"]
```

#### B. 实验总览页线框图

```text
+----------------------+-----------------------------------------------------------------------------+
| 左侧边栏             | 页面标题: 实验总览                                          [新建运行] [导入数据集] |
|----------------------|--------------------------------------------------------------------------|
| 检索问答             | [数据集总数] [运行总数] [成功运行数] [失败运行数] [最近运行状态]           |
| 超图展示             |--------------------------------------------------------------------------|
| HypergraphDB         | 最近运行                                                                  |
| 文档解析             | run_20260407_001 | Neurology 2-stage | RUNNING | 问题生成 | 45% | [查看详情] |
| 实验平台             |--------------------------------------------------------------------------|
|  - 实验总览          | 最近失败 / 待处理                    | 关键指标趋势                      |
|  - 数据集管理        | - run_xxx 在回答生成失败            | [阶段耗时趋势图]                 |
|  - 运行列表          | - dataset_xxx 未规范化              | [token 消耗趋势图]               |
|  - 结果对比          | - run_xxx 等待人工审批              | [成功率趋势图]                   |
| 设置                 |--------------------------------------------------------------------------|
|                      | 快速入口                                                                  |
|                      | [创建数据集] [开始复现模式] [开始实验模式] [查看最近结果]                  |
+----------------------+-----------------------------------------------------------------------------+
```

#### C. 数据集管理页线框图

```text
+--------------------------------------------------------------------------------------------------+
| 页面标题: 数据集管理                                                         [创建数据集]         |
+--------------------------------------------------------------------------------------------------+
| 筛选栏: [模式: 全部] [来源类型: 全部] [状态: 全部] [关键字搜索....................] [搜索]       |
+--------------------------------------------------------------------------------------------------+
| 左侧: 数据集列表                                 | 右侧: 当前数据集详情                         |
|--------------------------------------------------+-----------------------------------------------|
| > dataset_neuro_001                              | 数据集名称: Neurology Demo                    |
|   模式: reproduce                                | 模式: reproduce                               |
|   文件数: 3                                      | 来源类型: jsonl                               |
|   状态: ready                                    | 创建时间: 2026-04-07                          |
|--------------------------------------------------|-----------------------------------------------|
|   dataset_book_001                               | 文件列表                                      |
|   模式: experiment                               | - train.jsonl                                 |
|   文件数: 12                                     | - eval.jsonl                                  |
|   状态: normalized                               | - notes.md                                    |
|--------------------------------------------------|-----------------------------------------------|
|                                                  | 数据摘要                                      |
|                                                  | - 原始样本数: 520                             |
|                                                  | - 去重 context 数: 418                        |
|                                                  | - 总大小: 12.4 MB                             |
|                                                  |                                               |
|                                                  | 操作                                          |
|                                                  | [上传文件] [导入 jsonl] [执行规范化]          |
|                                                  | [查看样本预览] [创建运行]                     |
+--------------------------------------------------------------------------------------------------+
```

#### D. 运行列表页线框图

```text
+--------------------------------------------------------------------------------------------------+
| 页面标题: 运行列表                                                           [新建运行]           |
+--------------------------------------------------------------------------------------------------+
| 筛选栏: [状态] [模板] [数据集] [时间范围] [关键字搜索....................] [搜索]                |
+--------------------------------------------------------------------------------------------------+
| Run ID            | 数据集             | 模板              | 当前阶段     | 状态    | 操作       |
|-------------------+--------------------+-------------------+-------------+---------+------------|
| run_20260407_001  | dataset_neuro_001  | paper_reproduce   | 问题生成     | RUNNING | [详情][暂停]|
| run_20260407_002  | dataset_book_001   | custom_experiment | 回答生成     | PAUSED  | [详情][继续]|
| run_20260407_003  | dataset_neuro_001  | paper_reproduce   | 评分评估     | SUCCESS | [详情][复制]|
| run_20260407_004  | dataset_xxx        | paper_reproduce   | 知识库构建   | FAILED  | [详情][重跑]|
+--------------------------------------------------------------------------------------------------+
| 底部分页                                                                                          |
+--------------------------------------------------------------------------------------------------+
```

#### E. 运行详情页线框图

```text
+--------------------------------------------------------------------------------------------------+
| 返回运行列表 | 运行详情: run_20260407_001                                      [暂停] [继续]      |
+--------------------------------------------------------------------------------------------------+
| 数据集: dataset_neuro_001   模板: paper_reproduce   状态: RUNNING   创建时间: 2026-04-07        |
| 当前阶段: 问题生成           总耗时: 00:13:24         auto_continue: false                       |
+--------------------------------------------------------------------------------------------------+
| 流水线阶段条                                                                                      |
| [数据导入✓] -> [规范化✓] -> [Context 去重✓] -> [知识库构建✓] -> [问题生成 45%] -> [回答生成] ...  |
+--------------------------------------------------------------------------------------------------+
| 左侧: 阶段详情                                     | 右侧: 指标面板                               |
|---------------------------------------------------+-----------------------------------------------|
| 阶段名称: 问题生成                                 | 总耗时: 804s                                  |
| 批次进度: 3 / 6                                    | 平均每批耗时: 52s                             |
| 问题完成数: 60 / 120                               | LLM 输入 token: 182k                          |
| 成功: 58 失败: 2                                   | LLM 输出 token: 34k                           |
| 模式: manual gate                                  | 预估成本: $0.94                               |
|                                                   |                                               |
| 日志                                               | 小图表区域                                    |
| [2026-04-07 15:01] batch 1 start                   | [批次耗时柱状图]                              |
| [2026-04-07 15:02] batch 1 finish                  | [token 消耗折线图]                            |
| [2026-04-07 15:03] waiting for approval            |                                               |
|                                                   | 操作                                          |
| [继续下一批] [继续全部] [仅重跑失败项]             | [导出 run 报告]                               |
+---------------------------------------------------+-----------------------------------------------+
| 下方标签页                                                                                         |
| [工件预览] [问题列表] [回答结果] [评分结果] [错误项]                                               |
|--------------------------------------------------------------------------------------------------|
| 工件预览区                                                                                         |
| artifact: questions.json                                                                          |
| [前20条问题表格/JSON预览]                                                                          |
+--------------------------------------------------------------------------------------------------+
```

#### F. 结果对比页线框图

```text
+--------------------------------------------------------------------------------------------------+
| 页面标题: 结果对比                                                              [导出对比报告]    |
+--------------------------------------------------------------------------------------------------+
| 筛选条件: [数据集] [run A] [run B] [问题 stage] [mode 组合] [对比]                               |
+--------------------------------------------------------------------------------------------------+
| 上半区: 指标总览                                                                                   |
| [评分均值卡片] [胜率卡片] [总耗时对比] [总 token 对比]                                             |
+------------------------------------------------------+-------------------------------------------+
| 左侧: 评分制对比                                     | 右侧: 选择制对比                             |
| [雷达图]                                             | [模式对模式胜率矩阵]                         |
| [指标均值表]                                         | [Answer1 vs Answer2 胜率条形图]              |
+--------------------------------------------------------------------------------------------------+
| 下半区: 单题回答对比                                                                                 |
| 问题选择: [Q12 ▼]                                                                                   |
|--------------------------------------------------------------------------------------------------|
| 问题: xxx                                                                                           |
| 参考上下文摘要: xxx                                                                                 |
|--------------------------------------------------------------------------------------------------|
| Hyper 回答                     | Hyper-Lite 回答               | Naive 回答                  |
|-------------------------------+-------------------------------+-----------------------------|
| Markdown 预览                  | Markdown 预览                  | Markdown 预览                |
| 评分详情                        | 评分详情                        | 评分详情                      |
+--------------------------------------------------------------------------------------------------+
```



#### H. 视觉风格建议

V1 不建议在视觉上做过多实验性设计，优先保证清晰、专业、易答辩展示。

建议风格：

- 主色调偏中性蓝灰或青蓝
- 强调色用于状态：运行中、成功、失败、等待审批
- 页面结构采用“信息面板 + 状态条 + 可展开详情”的企业控制台风格
- 避免花哨动效，优先保证运行状态和日志信息的可读性
 
这套线框图主要服务于开发落地，后续实现时可在不改变信息结构的前提下进行样式微调。

## 14. 后端设计

### 14.1 总体策略

基于当前 `web-ui/backend/main.py` 增量扩展，不新增数据库。

建议新增模块：

- `experiment_store.py`
- `experiment_runner.py`
- `experiment_steps.py`
- `experiment_metrics.py`
- `experiment_api.py`

### 14.2 模块职责

#### `experiment_store.py`

负责：

- 读写 `dataset.json`
- 读写 `run.json`
- 读写 stage 状态文件
- 注册 artifact
- 查询运行列表

#### `experiment_runner.py`

负责：

- 创建 run
- 串行调度 stage
- 暂停 / 恢复 / 重跑
- 管理内存中的正在运行任务

#### `experiment_steps.py`

负责：

- 对 `Step_0 ~ Step_3`、`Eval` 封装统一调用接口
- 统一返回阶段结果和指标

#### `experiment_metrics.py`

负责：

- 记录耗时
- 聚合 token
- 估算成本
- 生成阶段指标快照

### 14.3 执行模型

V1 推荐采用单进程、后台异步任务模型：

- 使用 FastAPI + `asyncio.create_task`
- 运行中的任务保存在内存字典
- 关键状态写入 JSON 文件
- 服务重启后根据 JSON 恢复 run 状态为 `PAUSED` 或 `FAILED_RECOVERABLE`

### 14.4 并发策略

为简化实现，建议 V1 限制：

- 同一时刻最多运行 1 个重型任务
- 同一数据集只允许 1 个活跃 run

这样可以避免：

- 文件写冲突
- HyperRAG working_dir 污染
- token 统计混乱

## 15. API 初步设计

### 15.1 数据集 API

- `GET /experiments/datasets`
- `POST /experiments/datasets`
- `GET /experiments/datasets/{dataset_id}`
- `POST /experiments/datasets/{dataset_id}/upload`
- `POST /experiments/datasets/{dataset_id}/normalize`

### 15.2 Run API

- `GET /experiments/runs`
- `POST /experiments/runs`
- `GET /experiments/runs/{run_id}`
- `POST /experiments/runs/{run_id}/start`
- `POST /experiments/runs/{run_id}/pause`
- `POST /experiments/runs/{run_id}/resume`
- `POST /experiments/runs/{run_id}/continue-batch`
- `POST /experiments/runs/{run_id}/rerun-stage`

### 15.3 Artifact API

- `GET /experiments/runs/{run_id}/artifacts`
- `GET /experiments/runs/{run_id}/artifacts/{artifact_id}`
- `GET /experiments/runs/{run_id}/artifacts/{artifact_id}/preview`

### 15.4 Metrics API

- `GET /experiments/runs/{run_id}/metrics`
- `GET /experiments/runs/{run_id}/stages/{stage_id}/metrics`

### 15.5 实时状态 API

- `GET /experiments/runs/{run_id}/logs`
- `WS /experiments/ws`

## 16. 与现有代码的集成策略

### 16.1 推荐做法

不建议直接用前端按钮调用脚本文件并解析终端输出。

原因：

- 难以稳定提取状态
- 难以批次暂停
- 难以记录结构化指标
- 错误恢复能力弱

### 16.2 更稳妥的实现路径

建议把现有脚本逻辑逐步抽成可调用的 service 函数：

- `step0_extract_unique_contexts(...)`
- `step1_prepare_batches(...)`
- `step1_build_hyperrag_batch(...)`
- `step1_finalize_indexes(...)`
- `step2_generate_questions_batch(...)`
- `step3_generate_answers_batch(...)`
- `eval_scoring(...)` 或 `eval_scoring_batch(...)`
- `eval_selection(...)` 或 `eval_selection_batch(...)`

原脚本仍保留，用作 CLI 入口。

这样可以兼顾：

- 开发速度
- UI 集成能力
- 日志与指标采集

## 17. 工件预览设计

每个阶段都应允许用户查看代表性产物。

### 17.1 典型预览能力

- 数据规范化结果前 20 条
- 去重后的 context 前 20 条
- 问题列表
- 单题 reference
- 不同 mode 的回答并排预览
- 单题评分详情
- 选择评估单题裁决详情

### 17.2 图谱构建阶段的额外预览

建议提供：

- 顶点数和超边数总览
- 高频实体 Top N
- 高阶超边样例
- 当前构图日志

## 18. 实施顺序建议

为了保证毕设节奏，建议分 4 个小里程碑实施。

### M1: 后端 JSON 存储与 Run 骨架

目标：

- 数据集与 run 的 JSON 管理
- 创建 run
- run 列表与详情查询

### M2: 流水线调度与批次执行

目标：

- 串行 stage 调度
- `Step_0 ~ Step_3` 接入
- 批次暂停与继续

### M3: 前端运行详情与工件查看

目标：

- 流水线阶段条
- 日志与状态
- 工件预览
- 手动继续按钮

### M4: 指标与评估可视化

目标：

- 耗时、token、成本图表
- 回答对比
- 评分与选择评估展示

## 19. 阶段化实现规划

这一节用于指导实际开发推进，强调“每阶段只解决一类问题，每阶段结束立即验证”。

### 19.1 开发总原则

1. 先做后端骨架，再补前端可视化
2. 先打通复现模式，再扩展实验模式
3. 先保证 run 能跑，再提升可视化细节
4. 每阶段都要有可演示成果，而不是只完成底层代码
5. 每阶段完成后都执行一次最小回归验证

### 19.2 Phase 0: 基础准备与接口落点梳理

目标：

- 明确新增模块位置
- 明确现有可复用函数与最小重构范围
- 不写复杂功能，只做开发前准备

主要工作：

- 盘点 `reproduce/`、`evaluate/` 中可抽取为 service 的逻辑
- 确定 `web-ui/backend` 新增模块文件名
- 确定前端页面目录结构
- 确定 JSON 存储根目录结构

建议交付物：

- 模块结构草图
- 路由清单
- JSON 文件 schema 初稿

验证标准：

- 能清楚回答“每个功能落在哪个文件”
- 不再存在“先写页面再想后端”的不确定性

### 19.3 Phase 1: 运行骨架与 JSON 持久化

目标：

- 先把“实验平台”的最小后端骨架搭起来
- 支持数据集、run、stage 的 JSON 管理

后端实现：

- 新增 `experiment_store.py`
- 新增基础数据模型读写函数
- 实现：
  - 创建数据集
  - 查询数据集列表
  - 创建 run
  - 查询 run 列表
  - 查询 run 详情
- 定义 stage 初始化结构

前端实现：

- 左侧边栏新增 `实验平台`
- 新增页面骨架：
  - `实验总览`
  - `数据集管理`
  - `运行列表`
  - `运行详情`
- 页面先接假数据或静态数据

阶段交付物：

- 可打开实验平台页面
- 可创建一个 dataset JSON
- 可创建一个 run JSON
- 可在运行列表中看到 run

验证方式：

- 手动创建一个 dataset
- 手动创建一个 run
- 刷新页面后数据仍存在

完成标准：

- 不依赖数据库
- 基础增删查读通
- 页面路由和左侧边栏可正常访问

### 19.4 Phase 2: 复现模式前半段打通与 Step1 批次化

目标：

- 打通 `数据规范化 -> Context 去重 -> 知识库构建`
- 建立最小流水线调度能力
- 将知识库构建重构为可恢复的批次化阶段

后端实现：

- 新增 `experiment_runner.py`
- 封装：
  - `normalize_dataset(...)`
  - `step0_extract_unique_contexts(...)`
  - `step1_prepare_batches(...)`
  - `step1_build_hyperrag_batch(...)`
  - `step1_finalize_indexes(...)`
- 为 stage 增加状态流转
- 为每个 stage 写入：
  - `started_at`
  - `ended_at`
  - `duration_ms`
  - `status`
  - `artifact_ids`
- 为知识库构建阶段写入：
  - `batch_total`
  - `batch_done`
  - `checkpoint_path`
  - `failed_batches`

前端实现：

- 运行详情页显示阶段条
- 支持查看：
  - 当前阶段
  - 阶段状态
  - 基础日志
  - 产物列表
  - knowledge build 的 batch 进度

阶段交付物：

- 一个 run 能执行到知识库构建完成
- 能看到生成的 context 文件和缓存文件
- 运行详情页能正确显示前 4 个阶段状态
- 知识库构建中断后能够从最近 batch 恢复

验证方式：

- 导入一个已有 `jsonl` 数据集
- 执行复现模式 run
- 检查是否生成 `*_unique_contexts.json`
- 检查 HyperRAG cache 文件是否生成
- 人为中断知识库构建，再验证是否可从上一个成功 batch 继续

完成标准：

- Phase 2 完成后，平台已经具备“前半条流水线”的真实执行能力，并且 `Step1` 不再需要从头重跑

### 19.5 Phase 3: 问题生成与回答生成的批次执行

目标：

- 打通平台最关键的“人工可控批次运行”
- 让用户真正看到流水线在推进

后端实现：

- 封装：
  - `step2_generate_questions_batch(...)`
  - `step3_generate_answers_batch(...)`
- 在 run/stage 中加入：
  - `batch_total`
  - `batch_done`
  - `progress`
  - `allow_resume`
  - `failed_items`
- 实现：
  - `continue-batch`
  - `resume`
  - `rerun-failed-items`

前端实现：

- 运行详情页支持：
  - `继续下一批`
  - `继续全部`
  - `仅重跑失败项`
- 展示批次进度、成功数、失败数
- 支持预览：
  - 问题列表
  - 回答结果

阶段交付物：

- 问题生成可以按批次推进
- 回答生成可以按 mode 保存结果
- 用户可以人工控制继续

验证方式：

- 设置 `question_target_count=20`，`question_batch_size=5`
- 连续点击 4 次“继续下一批”，观察问题数是否正确累积
- 选择 `hyper` 和 `naive` 生成回答，确认产物分开保存

完成标准：

- Phase 3 完成后，平台已经把所有核心高成本阶段都纳入批次化执行框架

### 19.6 Phase 4: 评估与结果对比

目标：

- 打通评分评估与选择评估
- 把结果展示成能用于论文汇报和答辩演示的页面

后端实现：

- 封装：
  - `eval_scoring(...)`
  - `eval_selection(...)`
- 聚合评分结果
- 生成对比摘要 JSON

前端实现：

- 结果对比页
- 评分指标展示：
  - 雷达图
  - 均值表
- 选择评估展示：
  - 胜率矩阵
  - 单题对比

阶段交付物：

- 可对两个 mode 做选择评估
- 可查看评分评估结果
- 可在 UI 中并排看回答与评估

验证方式：

- 选择同一数据集上的两个 mode
- 执行评分评估与选择评估
- 验证图表与原始 JSON 是否一致

完成标准：

- Phase 4 完成后，平台从“能跑”升级到“能展示实验价值”

### 19.7 Phase 5: 指标采集与 run 报告

目标：

- 把持续观测能力补完整
- 让平台更像简化版实验控制台

后端实现：

- 新增 `experiment_metrics.py`
- 对 LLM、Embedding、阶段执行增加 token/耗时统计
- 生成 run summary

前端实现：

- 运行详情页增加图表卡片
- 实验总览页显示最近运行指标
- 支持导出 run 报告

阶段交付物：

- 阶段耗时图
- token 统计图
- 成本估算
- run summary

验证方式：

- 对同一 run 检查阶段耗时是否正确
- 对比回答生成前后 token 累计变化
- 检查导出报告与页面展示一致

完成标准：

- Phase 5 完成后，平台具备“持续观测”价值，而不只是流程编排

### 19.8 Phase 6: 实验模式最小落地

目标：

- 在不引入复杂数据工程的前提下，让用户可以上传原始文档做最小实验

后端实现：

- 复用现有 `file_manager.py`
- 新增最小规范化流程：
  - 文件读取
  - 文本抽取
  - 标准化为平台内部 `jsonl`

前端实现：

- 数据集管理页增加：
  - 原始文件导入
  - 规范化结果预览

阶段交付物：

- 一个 `txt/md/pdf/docx` 数据集能转换为标准化 context
- 可基于该数据集启动实验模式 run

验证方式：

- 上传 1 到 2 份原始文件
- 执行规范化
- 验证生成 `normalized/*.jsonl`
- 验证后续可以进入复现式流水线

完成标准：

- 实验模式不是论文复现级别的完整数据工程，但已足够用于毕设展示

### 19.9 建议的真实开发顺序

如果按最小风险推进，推荐实际开发顺序如下：

1. Phase 1
2. Phase 2
3. Phase 3
4. Phase 4
5. Phase 5
6. Phase 6

其中：

- `Phase 1~3` 是必须项
- `Phase 4~5` 是答辩展示价值最高的增强项
- `Phase 6` 是在时间允许情况下补齐的扩展项

### 19.10 每阶段验收清单

每个阶段结束都建议做一次固定格式验收：

1. 功能是否跑通
2. JSON 状态是否正确落盘
3. 页面是否能正确展示状态
4. 错误是否有可读提示
5. 刷新页面后是否还能恢复状态
6. 是否保留了演示价值

### 19.11 建议的首个开发 Sprint

如果下一步要直接进入实现，建议先做一个很小的 Sprint 1：

- 新增实验平台左侧边栏入口
- 新增 3 个前端空页面：
  - 实验总览
  - 数据集管理
  - 运行列表
- 新增后端 `experiment_store.py`
- 打通：
  - 创建数据集
  - 创建 run
  - 查询列表
  - 查询详情

Sprint 1 完成后，就已经能看到平台雏形，后面再逐步把真实运行能力接上。

## 20. 风险与控制

### 20.1 风险

1. 当前脚本是文件驱动，不是任务驱动
2. token usage 并未完整暴露
3. 如果不批次化，`Step_1`、`Step_2`、`Step_3` 容易因为中断造成整体重跑
4. 原始文档转标准 `jsonl` 的规则容易膨胀

### 20.2 控制策略

1. V1 优先做复现模式
2. 实验模式只做最小规范化
3. 对高成本阶段直接做批次级可观测，不再只停留在阶段级
4. 统一通过 JSON 持久化状态，避免引入数据库复杂度

## 21. 建议的最小可交付版本

如果必须继续收敛范围，我建议最小可交付版本只包含：

1. 数据集导入
2. Context 去重
3. 知识库构建
4. 问题生成
5. 回答生成
6. 运行详情页
7. 批次继续
8. 基础耗时与 token 展示

评估页可以在第二阶段补齐，但如果时间允许，应优先做评分评估展示。

## 22. 审批结果

已确认通过的设计决策：

1. 同意平台分为 `复现模式` 和 `实验模式`
2. 同意 V1 只采用 JSON 文件持久化，不引入数据库
3. 同意 V1 限制为单用户、低并发、同一时刻最多 1 个重型 run
4. 同意前端使用“业务阶段名”而非直接展示 `Step_0 ~ Step_3`
5. 同意所有高耗时、高成本阶段采用“批次 + 手动继续/自动继续 + 断点恢复”的方式
6. 同意 V1 优先打通复现模式，再逐步增强实验模式
7. 同意沿用现有左侧边栏导航，不改为顶部导航

## 23. 结论与下一步

当前方案已经完成初步设计审批，下一步应进入按阶段实施的开发模式。

建议直接从 `Phase 1 / Sprint 1` 开始，先落地：

- 左侧边栏入口
- 实验页面骨架
- JSON 存储骨架
- dataset/run 基础 API

这样可以最快看到平台雏形，并为后续接入真实流水线打基础。
