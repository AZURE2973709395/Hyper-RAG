# Hyper-RAG 统一配置中心与运行时快照设计方案

## 1. 文档信息

- 文档版本: v0.1
- 文档状态: 待审批
- 适用范围: `web-ui`、实验平台、对话页、文件嵌入页、`hyperrag/`
- 关联文档:
  - `docs/EXPERIMENT_PIPELINE_DESIGN.md`
  - `docs/PROMPT_SYSTEM_MIGRATION_GUIDE.md`

## 2. 背景

当前项目已经具备以下基础能力：

- 实验平台已经支持 `run` 级配置快照与 `stage` 级配置查看/修改
- 实验平台已经支持批次化阶段执行
- 后端已有 `settings.json`，承载默认模型、Embedding、数据库等全局设置
- 对话页直接调用 `/hyperrag/query`
- 文件嵌入页直接调用 `/files/embed-with-progress`
- Prompt 可视化管理已有一份独立迁移设计，但尚未真正融入实验平台和其他页面

随着实验平台逐步完善，现状开始暴露出明显问题：

1. `settings.json` 同时承担“系统默认配置”和“运行时真实配置”两种职责，边界混乱。
2. LLM、Embedding、Prompt 仍然缺少统一的配置资产管理入口。
3. 新建实验运行时，用户无法明确选择“哪一套配置作为这次实验的基准”。
4. 对话页、文件嵌入页、实验平台各自使用配置，难以复用，也难以复现。
5. Prompt 体系被分散在：
   - `experiment_runner.py` 的阶段 Prompt 常量
   - `hyperrag/prompt.py` 的内部 Prompt 常量
   - 未来可能新增的页面 Prompt
6. Embedding 配置虽然可以全局改，但没有“配置资产化”，也没有和数据库/知识库建立强绑定关系。

本方案的目标，就是把这些能力统一收束为一个轻量、可复用、可快照、可扩展的配置中心。

## 3. 目标与原则

## 3.1 目标

构建一套统一的配置资产体系，覆盖三类配置：

1. `LLM 配置`
2. `Embedding 配置`
3. `Prompt 配置`

并让它们同时服务于以下场景：

1. 实验平台新建运行
2. 实验平台运行详情中的阶段级动态调整
3. 对话页
4. 文件嵌入页

## 3.2 核心原则

1. 轻量优先
   只使用 JSON 文件持久化，不引入数据库。

2. 配置资产化
   用户管理的是“可复用的配置资产”，而不是只改一份 `settings.json`。

3. 运行快照化
   实际运行时永远基于复制后的快照，不直接引用可变资产。

4. 页面共享化
   实验平台、对话页、文件嵌入页共享同一套配置资产中心。

5. 兼容优先
   保留 `settings.json` 作为默认值和兼容层，不一次性推翻现有实现。

6. 可观测优先
   每一次运行、每一次嵌入任务、每一个对话会话，都应该能看到自己实际使用的配置快照。

7. 技术上必须真实可行
   例如对话页虽然可以展示 Embedding 选择器，但不能允许用户随意用不兼容的 Embedding 去查询一个已建好的向量库。

## 4. 总体设计结论

建议在现有实验平台下扩展一个统一的“配置中心”，但不新增顶级左侧导航。

建议结构：

- 左侧边栏保持不变
- `实验平台` 下新增或扩展一个 `配置中心` 页面
- 配置中心分为 3 个标签页：
  - `LLM 配置`
  - `Embedding 配置`
  - `Prompt 配置`

整体采用“两层模型”：

1. `Asset`
   可复用配置资产，可被多个页面和运行选择。

2. `Snapshot`
   某次运行/某次嵌入/某次对话真正使用的冻结副本。

一句话概括：

**配置中心负责管理“模板资产”，运行时页面负责生成“快照实例”。**

## 5. 总体架构

```mermaid
flowchart LR
    A["配置中心<br/>LLM / Embedding / Prompt Assets"] --> B["实验平台<br/>Create Run"]
    A --> C["对话页<br/>Session Config"]
    A --> D["文件嵌入页<br/>Embed Job Config"]

    B --> E["Run Config Snapshot"]
    C --> F["Conversation Session Snapshot"]
    D --> G["Database / Embed Job Snapshot"]

    E --> H["Experiment Runner"]
    F --> I["/hyperrag/query"]
    G --> J["/files/embed-with-progress"]

    H --> K["HyperRAG Runtime"]
    I --> K
    J --> K
```

## 6. 核心对象模型

## 6.1 LLMProfile

表示一套完整的 LLM 调用配置。

建议字段：

- `llm_profile_id`
- `name`
- `description`
- `provider`
- `model_name`
- `base_url`
- `api_key_mode`: `inherit_settings` / `custom`
- `api_key`: 仅 `custom` 时存在
- `max_tokens`
- `temperature`
- `tags`
- `is_builtin`
- `readonly`
- `version`
- `created_at`
- `updated_at`

说明：

- `api_key_mode=inherit_settings` 时，运行时仍从 `settings.json.apiKey` 取值
- `api_key_mode=custom` 时，资产自身带密钥
- 列表接口返回时应对 `api_key` 做脱敏

## 6.2 EmbeddingProfile

表示一套完整的 Embedding 调用配置。

建议字段：

- `embedding_profile_id`
- `name`
- `description`
- `provider`
- `model_name`
- `base_url`
- `api_key_mode`: `inherit_settings` / `custom`
- `api_key`
- `embedding_dim`
- `tags`
- `is_builtin`
- `readonly`
- `version`
- `created_at`
- `updated_at`

关键补充：

- Embedding 配置不能只看模型名，还必须显式保存 `embedding_dim`
- 数据库、实验 run 的知识库一旦构建完成，就必须记录自己的 Embedding 快照
- 后续查询时只能选择“兼容的 Embedding 配置”

## 6.3 PromptProfile

Prompt 配置不能只设计成“单一文本框”，因为系统存在两类 Prompt：

1. 单模板 Prompt
   例如：
   - 问题生成
   - 评分评估
   - 选择评估
   - LLM 直聊的 system prompt

2. Prompt Bundle
   例如 HyperRAG 内部其实是一组 Prompt：
   - `entity_extraction`
   - `entity_continue_extraction`
   - `entity_if_loop_extraction`
   - `summarize_entity_descriptions`
   - `summarize_entity_additional_properties`
   - `summarize_relation_descriptions`
   - `summarize_relation_keywords`
   - `keywords_extraction`
   - `rag_response`
   - `naive_rag_response`

因此建议 `PromptProfile` 支持两种子类型。

建议字段：

- `prompt_profile_id`
- `name`
- `description`
- `profile_type`: `single_template` / `bundle`
- `target_family`
- `target_keys`
- `template`
- `template_map`
- `variables`
- `tags`
- `is_builtin`
- `readonly`
- `version`
- `created_at`
- `updated_at`

### target_family 建议枚举

- `experiment_question_generation`
- `experiment_scoring_evaluation`
- `experiment_selection_evaluation`
- `hyperrag_insert`
- `hyperrag_query`
- `chat_llm_system`

### 说明

- `single_template` 只用 `template`
- `bundle` 使用 `template_map`
- `variables` 可复用 `PROMPT_SYSTEM_MIGRATION_GUIDE.md` 中的变量提取逻辑
- `hyperrag_insert` 和 `hyperrag_query` 都应该是 `bundle`

## 7. Prompt 目标映射结论

这是本方案中最关键的一点。

### 7.1 实验平台

- `04_knowledge_build`
  - LLM: 可选
  - Embedding: 可选
  - Prompt: 可选，但这里不是单模板，而是 `hyperrag_insert` 类型的 Prompt Bundle

- `05_question_generation`
  - LLM: 可选
  - Embedding: 不需要
  - Prompt: 可选，类型是 `experiment_question_generation`

- `06_answer_generation`
  - LLM: 可选
  - Embedding: 不能独立改，必须继承知识库构建阶段的 Embedding
  - Prompt: 可选，类型是 `hyperrag_query` 类型的 Prompt Bundle

- `07_scoring_evaluation`
  - LLM: 可选
  - Prompt: 可选，类型是 `experiment_scoring_evaluation`

- `08_selection_evaluation`
  - LLM: 可选
  - Prompt: 可选，类型是 `experiment_selection_evaluation`

### 7.2 对话页

对话页分两种情况：

1. `mode=llm`
   - 使用 `chat_llm_system` 类型 Prompt

2. `mode=hyper / hyper-lite / naive / graph`
   - 使用 `hyperrag_query` 类型 Prompt Bundle

Embedding 选择器也可以提供，但必须遵守兼容性规则：

- 当前数据库若已绑定 `embedding_profile`
- 那么只允许选择与其兼容的 Embedding 配置
- 不兼容时禁止发送请求，并提示“当前数据库需重建知识库”

### 7.3 文件嵌入页

文件嵌入页应支持选择：

- LLM 配置
- Embedding 配置
- `hyperrag_insert` Prompt Bundle

这三者共同决定一次嵌入任务如何构建知识库。

## 8. JSON 存储设计

建议新增目录：

```text
web-ui/backend/config_data/
├── llm_profiles.json
├── embedding_profiles.json
├── prompt_profiles.json
└── app_defaults.json
```

### 8.1 llm_profiles.json

```json
{
  "metadata": {
    "version": "1.0.0",
    "last_updated": "2026-04-08T12:00:00+08:00"
  },
  "items": {
    "llm_openai_gpt5mini": {
      "llm_profile_id": "llm_openai_gpt5mini",
      "name": "OpenAI GPT-5-mini",
      "provider": "openai",
      "model_name": "gpt-5-mini",
      "base_url": "https://api.openai.com/v1",
      "api_key_mode": "inherit_settings",
      "max_tokens": 2000,
      "temperature": 0.7,
      "version": "1.0.0",
      "is_builtin": true,
      "readonly": false
    }
  }
}
```

### 8.2 embedding_profiles.json

```json
{
  "metadata": {
    "version": "1.0.0",
    "last_updated": "2026-04-08T12:00:00+08:00"
  },
  "items": {
    "emb_dashscope_v3_1024": {
      "embedding_profile_id": "emb_dashscope_v3_1024",
      "name": "DashScope text-embedding-v3",
      "provider": "openai-compatible",
      "model_name": "text-embedding-v3",
      "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
      "api_key_mode": "inherit_settings",
      "embedding_dim": 1024,
      "version": "1.0.0",
      "is_builtin": true,
      "readonly": false
    }
  }
}
```

### 8.3 prompt_profiles.json

```json
{
  "metadata": {
    "version": "1.0.0",
    "last_updated": "2026-04-08T12:00:00+08:00"
  },
  "items": {
    "prompt_question_stage2_default": {
      "prompt_profile_id": "prompt_question_stage2_default",
      "name": "问题生成 Stage2 默认 Prompt",
      "profile_type": "single_template",
      "target_family": "experiment_question_generation",
      "target_keys": ["05_question_generation"],
      "template": "...",
      "variables": [
        { "name": "context", "type": "string", "required": true }
      ],
      "version": "1.0.0"
    },
    "prompt_hyperrag_insert_default": {
      "prompt_profile_id": "prompt_hyperrag_insert_default",
      "name": "HyperRAG 默认构建 Prompt 集",
      "profile_type": "bundle",
      "target_family": "hyperrag_insert",
      "target_keys": [
        "entity_extraction",
        "entity_continue_extraction",
        "entity_if_loop_extraction",
        "summarize_entity_descriptions",
        "summarize_entity_additional_properties",
        "summarize_relation_descriptions",
        "summarize_relation_keywords"
      ],
      "template_map": {
        "entity_extraction": "...",
        "entity_continue_extraction": "...",
        "entity_if_loop_extraction": "..."
      },
      "version": "1.0.0"
    }
  }
}
```

### 8.4 app_defaults.json

建议新增页面级默认绑定，不再全部塞进 `settings.json`。

```json
{
  "default_llm_profile_id": "llm_openai_gpt5mini",
  "default_embedding_profile_id": "emb_dashscope_v3_1024",
  "default_prompt_bindings": {
    "chat_llm_system": "prompt_chat_system_default",
    "hyperrag_insert": "prompt_hyperrag_insert_default",
    "hyperrag_query": "prompt_hyperrag_query_default",
    "05_question_generation": "prompt_question_stage2_default",
    "07_scoring_evaluation": "prompt_scoring_default",
    "08_selection_evaluation": "prompt_selection_default"
  }
}
```

## 9. settings.json 的定位调整

本方案不建议删除 `settings.json`，但建议重新定义它的职责。

### 9.1 迁移后的 settings.json

保留职责：

- 全局 API Key 默认值
- 当前默认数据库
- 系统级非实验参数
- 兼容旧逻辑的兜底默认值

不再承担的职责：

- 唯一的模型配置来源
- 唯一的 Embedding 配置来源
- 唯一的 Prompt 来源

### 9.2 推荐关系

优先级建议如下：

1. 请求显式传入的快照
2. 页面/运行绑定的已解析快照
3. 配置中心中的默认 profile
4. `settings.json`
5. 代码硬编码默认值

## 10. 快照策略

## 10.1 实验运行

新建 run 时，不直接保存 profile 引用，而是先解析，再复制一份到 `config_snapshot`。

建议 run 的 `config_snapshot` 升级为：

```json
{
  "config_version": 3,
  "source_assets": {
    "llm_profile": {
      "id": "llm_openai_gpt5mini",
      "name": "OpenAI GPT-5-mini",
      "version": "1.0.0"
    },
    "embedding_profile": {
      "id": "emb_dashscope_v3_1024",
      "name": "DashScope text-embedding-v3",
      "version": "1.0.0"
    },
    "prompt_bindings": {
      "04_knowledge_build": {
        "id": "prompt_hyperrag_insert_default",
        "version": "1.0.0"
      },
      "05_question_generation": {
        "id": "prompt_question_stage2_default",
        "version": "1.0.0"
      },
      "06_answer_generation": {
        "id": "prompt_hyperrag_query_default",
        "version": "1.0.0"
      }
    }
  },
  "runtime_settings": {
    "llm": {},
    "embedding": {}
  },
  "stage_configs": {
    "04_knowledge_build": {
      "params": {},
      "model": {},
      "embedding": {},
      "prompt_bundle": {}
    },
    "05_question_generation": {
      "params": {},
      "model": {},
      "prompt_template": ""
    },
    "06_answer_generation": {
      "params": {},
      "model": {},
      "query": {},
      "prompt_bundle": {}
    }
  }
}
```

含义：

- `source_assets` 只做溯源展示
- 真正执行只依赖 `runtime_settings` 和 `stage_configs`
- 后续即使原始 profile 被修改，run 也不受影响

## 10.2 对话页

对话页不必生成持久化 run，但应生成“会话级快照”。

建议保存在前端 conversation metadata 中：

```json
{
  "config_snapshot": {
    "llm": {},
    "embedding": {},
    "prompt": {},
    "selected_database": "xxx.hgdb"
  }
}
```

并在每次请求时传给后端。

这样对话历史就能复现“这段对话当时用的是哪套配置”。

## 10.3 文件嵌入页

文件嵌入页应为每一次嵌入任务生成一次任务快照，并落盘到数据库工作目录。

建议文件：

```text
hyperrag_cache/<database_name>/knowledge_profile.json
```

建议内容：

```json
{
  "database_name": "xxx",
  "built_at": "2026-04-08T12:00:00+08:00",
  "llm": {},
  "embedding": {},
  "prompt_binding": {
    "id": "prompt_hyperrag_insert_default",
    "version": "1.0.0"
  },
  "chunking": {
    "chunk_token_size": 1000,
    "chunk_overlap_token_size": 200
  }
}
```

这个文件以后也可作为对话页的兼容性判断依据。

## 11. 后端模块设计

建议新增轻量后端模块：

```text
web-ui/backend/
├── config_center_store.py
├── config_center_service.py
├── prompt_profile_manager.py
└── config_center_models.py
```

### 11.1 config_center_store.py

职责：

- 读写 `llm_profiles.json`
- 读写 `embedding_profiles.json`
- 读写 `prompt_profiles.json`
- 读写 `app_defaults.json`
- 原子写入
- 线程锁保护

### 11.2 config_center_service.py

职责：

- CRUD 逻辑
- 配置解析
- 脱敏输出
- profile 克隆
- 兼容性判断
- 生成运行时快照

### 11.3 prompt_profile_manager.py

职责：

- 复用 `PROMPT_SYSTEM_MIGRATION_GUIDE.md` 中已有思路
- 变量提取
- Prompt 测试
- 单模板与 Bundle 的格式校验

## 12. API 设计

## 12.1 配置中心 CRUD

建议接口：

- `GET /config-center/llm-profiles`
- `POST /config-center/llm-profiles`
- `GET /config-center/llm-profiles/{profile_id}`
- `PUT /config-center/llm-profiles/{profile_id}`
- `DELETE /config-center/llm-profiles/{profile_id}`

- `GET /config-center/embedding-profiles`
- `POST /config-center/embedding-profiles`
- `GET /config-center/embedding-profiles/{profile_id}`
- `PUT /config-center/embedding-profiles/{profile_id}`
- `DELETE /config-center/embedding-profiles/{profile_id}`

- `GET /config-center/prompt-profiles`
- `POST /config-center/prompt-profiles`
- `GET /config-center/prompt-profiles/{profile_id}`
- `PUT /config-center/prompt-profiles/{profile_id}`
- `DELETE /config-center/prompt-profiles/{profile_id}`

## 12.2 Prompt 测试接口

建议接口：

- `POST /config-center/prompt-profiles/{profile_id}/test`

行为：

- `single_template` 按变量填充后返回预览
- `bundle` 支持指定 `prompt_key` 做单项测试或只做结构校验

## 12.3 配置解析接口

建议接口：

- `POST /config-center/resolve`
- `GET /config-center/defaults`
- `PUT /config-center/defaults`

用途：

- 前端在“新建运行”时预览最终快照
- 前端在“对话页/文件嵌入页”选择配置时做预检查
- 统一管理页面级默认 profile 绑定

## 12.4 实验平台接口扩展

### 新建运行

现有：

- `POST /experiments/runs`

建议扩展请求体：

```json
{
  "dataset_id": "...",
  "template_id": "paper_reproduce",
  "name": "...",
  "base_profile_selection": {
    "llm_profile_id": "llm_openai_gpt5mini",
    "embedding_profile_id": "emb_dashscope_v3_1024",
    "prompt_bindings": {
      "04_knowledge_build": "prompt_hyperrag_insert_default",
      "05_question_generation": "prompt_question_stage2_default",
      "06_answer_generation": "prompt_hyperrag_query_default",
      "07_scoring_evaluation": "prompt_scoring_default",
      "08_selection_evaluation": "prompt_selection_default"
    }
  },
  "config_snapshot": {
    "build_batch_size": 10
  }
}
```

后端行为：

1. 读取选中的 profile
2. 解析为运行时配置
3. 深拷贝进 `config_snapshot`
4. 写入 `source_assets`
5. 再叠加用户当前表单内的局部 override

### 阶段配置修改

现有接口：

- `PATCH /experiments/runs/{run_id}/stages/{stage_id}/config`

继续保留，但允许新增字段：

- `prompt_profile_binding`
- `prompt_template`
- `prompt_bundle`

后端处理建议：

- 如果传 `prompt_profile_binding`
  - 先解析 profile
  - 再把解析结果复制进当前 stage config
- 如果传 `prompt_template` 或 `prompt_bundle`
  - 视为直接改快照

## 12.5 对话页接口扩展

现有：

- `POST /hyperrag/query`

建议扩展请求体：

```json
{
  "question": "...",
  "mode": "hyper",
  "database": "xxx.hgdb",
  "query_config": {
    "llm_profile_id": "llm_openai_gpt5mini",
    "embedding_profile_id": "emb_dashscope_v3_1024",
    "prompt_profile_id": "prompt_hyperrag_query_default"
  },
  "resolved_snapshot": {
    "llm": {},
    "embedding": {},
    "prompt_bundle": {}
  }
}
```

建议后端优先使用 `resolved_snapshot`，没有时再按 `profile_id` 解析。

## 12.6 文件嵌入接口扩展

现有：

- `POST /files/embed`
- `POST /files/embed-with-progress`

建议扩展请求体：

```json
{
  "file_ids": ["..."],
  "chunk_size": 1000,
  "chunk_overlap": 200,
  "config_selection": {
    "llm_profile_id": "llm_openai_gpt5mini",
    "embedding_profile_id": "emb_dashscope_v3_1024",
    "prompt_profile_id": "prompt_hyperrag_insert_default"
  },
  "resolved_snapshot": {
    "llm": {},
    "embedding": {},
    "prompt_bundle": {}
  }
}
```

## 12.7 数据库知识库画像接口

为了让对话页知道“当前数据库由哪套 Embedding 构建”，建议补充接口：

- `GET /hyperrag/databases/{database_name}/knowledge-profile`

返回：

- 当前数据库的 `knowledge_profile.json`
- 若不存在，则返回 `null` 并标记为 `unknown`

这个接口将直接服务于：

- 对话页 Embedding 兼容性过滤
- 文件嵌入页重建确认提示
- 前端展示数据库构建元信息

## 13. HyperRAG 内部 Prompt 扩展设计

这是能否落地的技术关键。

当前 `hyperrag/operate.py` 直接读取全局 `PROMPTS["xxx"]`。如果继续这样做，就无法安全支持“某个 run 用一套 Prompt，另一个页面用另一套 Prompt”。

因此建议做一个小而关键的内核改造：

### 13.1 不直接全局覆盖 `PROMPTS`

不建议在运行时直接改 `hyperrag.prompt.PROMPTS` 全局变量，因为：

- 对话页、实验平台、文件嵌入页可能并发使用
- 会造成不同请求之间相互污染

### 13.2 建议实现 `get_prompt(...)`

在 `hyperrag/operate.py` 中引入统一方法：

```python
def get_prompt(global_config: dict, key: str) -> str:
    override_map = (global_config or {}).get("prompt_overrides") or {}
    return override_map.get(key) or PROMPTS[key]
```

然后把原本的：

- `PROMPTS["entity_extraction"]`
- `PROMPTS["keywords_extraction"]`
- `PROMPTS["rag_response"]`

替换成：

- `get_prompt(global_config, "entity_extraction")`
- `get_prompt(global_config, "keywords_extraction")`
- `get_prompt(global_config, "rag_response")`

### 13.3 注入方式

`HyperRAG` 构造时通过：

- `addon_params`
- 或显式新增 `prompt_overrides`

把 bundle 注入 `global_config`。

### 13.4 影响范围

这样可以同时支持：

- 文件嵌入页使用自定义插入 Prompt Bundle
- 实验 `04_knowledge_build` 使用自定义插入 Prompt Bundle
- 对话页和实验 `06_answer_generation` 使用自定义 Query Prompt Bundle

## 14. Embedding 兼容性规则

这一节必须明确，否则功能会看起来“支持选择”，但实际上会制造错误。

## 14.1 为什么不能任意切换

一个已建好的知识库，其向量索引已经由某个 Embedding 模型和维度生成。

如果查询时换了另一个 Embedding 模型：

- 维度可能不一致，直接报错
- 即使维度一致，语义空间也可能不一致，召回质量会严重失真

## 14.2 设计结论

### 文件嵌入页

可以自由选择 Embedding 配置，因为这是“构建知识库”的入口。

### 实验平台

- `04_knowledge_build` 可以选择 Embedding
- `06_answer_generation` 不允许独立选择 Embedding，必须继承 `04_knowledge_build`

### 对话页

对话页可以显示 Embedding 配置选择器，但只能选择：

- 与当前数据库 `knowledge_profile.json` 一致的 profile
- 或与其明确兼容的 profile

否则：

- 前端阻止提交
- 后端再次校验
- 提示“当前数据库由某 Embedding 配置构建，如需切换请重新构建知识库”

## 15. 实验平台接入方案

## 15.1 新建运行页改造

现有新建运行弹窗只暴露了：

- 批次大小
- 问题阶段数
- 回答模式
- 自动继续

建议增加“基础配置选择”区块：

- 基础 LLM 配置
- 基础 Embedding 配置
- 阶段 Prompt 绑定
  - 知识库构建 Prompt
  - 问题生成 Prompt
  - 回答生成 Prompt
  - 评分 Prompt
  - 选择 Prompt

选择完成后，右侧展示“本次运行将复制出的配置快照摘要”。

## 15.2 Run Detail 页

继续保留当前阶段详情页中的配置查看/编辑能力，但数据结构扩展为：

- `model`
- `embedding`
- `query`
- `prompt_template`
- `prompt_bundle`
- `source_binding`

### 阶段级编辑规则建议

- `04_knowledge_build`
  - `PENDING`: 可全量修改
  - 已开始后: 锁定，若需修改必须从该阶段重跑

- `05_question_generation`
  - `PENDING`: 可全量修改
  - 已开始后: 可修改 `model`、`prompt_template`、`params.batch_size`

- `06_answer_generation`
  - `PENDING`: 可全量修改
  - 已开始后: 可修改 `model`、`query`、`prompt_bundle`、`params.batch_size`
  - `embedding` 永远只读，显示为“继承自知识库构建”

- `07/08`
  - `PENDING`: 可全量修改
  - 已开始后: 可修改 `model`、`prompt_template`、`params.batch_size`

## 16. 对话页接入方案

## 16.1 页面交互设计

在对话页顶部新增一个可折叠的“会话配置栏”：

- 当前数据库
- LLM 配置选择
- Embedding 配置选择
- Prompt 配置选择
- 当前配置来源说明

### 交互逻辑

- 切换数据库时，自动加载数据库对应的 `knowledge_profile`
- 根据数据库 Embedding 兼容性过滤可选项
- 切换 `mode` 时，自动切换 Prompt 列表过滤规则：
  - `llm` 模式只展示 `chat_llm_system`
  - RAG 模式只展示 `hyperrag_query`

## 16.2 会话快照

建议每个 conversation 记录：

- `database`
- `query_mode`
- `llm_snapshot`
- `embedding_snapshot`
- `prompt_snapshot`

这样一个会话即使隔几天打开，也能还原当时配置。

## 17. 文件嵌入页接入方案

## 17.1 页面交互设计

在文件嵌入页当前“嵌入设置”区块中扩展：

- LLM 配置选择
- Embedding 配置选择
- Prompt 配置选择
- chunk size
- chunk overlap

并在任务启动前给出一段摘要：

- 将写入哪个数据库
- 使用哪套 LLM
- 使用哪套 Embedding
- 使用哪套 Prompt Bundle
- 当前数据库若已存在不兼容配置，是否阻止或提示重建

## 17.2 数据库存档

建议标准文件嵌入页也落盘：

- `knowledge_profile.json`
- `last_embed_job.json`

用于：

- 对话页读取兼容性
- 后续排障
- 前端展示当前知识库构建参数

## 18. Prompt 系统迁移策略

这部分直接参考 `docs/PROMPT_SYSTEM_MIGRATION_GUIDE.md`，但不建议原样照搬，而是升级为统一配置中心的一部分。

建议复用内容：

1. Prompt CRUD 思路
2. Prompt 变量提取
3. Prompt 测试器
4. 版本号递增
5. 前端编辑器交互

建议升级内容：

1. 从“只有 Prompt”升级为“LLM / Embedding / Prompt 三类资产”
2. Prompt 新增 `bundle` 类型
3. Prompt 新增 `target_family`
4. Prompt 不只服务实验平台，也服务对话页和文件嵌入页

## 19. 前端页面线框图

## 19.1 实验平台 / 配置中心

```text
┌──────────────────────────────────────────────────────────────────┐
│ 配置中心                                                         │
│ 说明：统一管理 LLM / Embedding / Prompt 资产                     │
├──────────────────────────────────────────────────────────────────┤
│ [LLM 配置] [Embedding 配置] [Prompt 配置]                        │
├──────────────────────────────────────────────────────────────────┤
│ 搜索框 [___________]   标签筛选 [全部▼]   [新建配置]             │
├──────────────────────────────────────────────────────────────────┤
│ 名称            类型/目标            版本     状态     操作       │
│ GPT-5-mini      openai               1.0.0    内置     编辑 复制  │
│ text-emb-v3     embedding            1.0.0    自定义   编辑 删除  │
│ 问题生成默认     exp_question         1.0.1    自定义   编辑 测试  │
│ HyperRAG查询集   hyperrag_query       1.0.0    内置     查看 复制  │
└──────────────────────────────────────────────────────────────────┘
```

## 19.2 新建运行弹窗

```text
┌──────────────────────────────────────────────────────────────┐
│ 新建运行                                                     │
├──────────────────────────────────────────────────────────────┤
│ 运行名称 [______________________________________________]   │
│ 数据集   [数据集A ▼]                                         │
│ 模板     [论文复现 ▼]                                        │
├──────────────────────────────────────────────────────────────┤
│ 基础配置                                                     │
│ LLM 配置         [GPT-5-mini ▼]                              │
│ Embedding 配置   [text-embedding-v3-1024 ▼]                  │
│ 知识库构建 Prompt [HyperRAG 插入默认集 ▼]                    │
│ 问题生成 Prompt   [问题生成 Stage2 默认 ▼]                   │
│ 回答生成 Prompt   [HyperRAG 查询默认集 ▼]                    │
│ 评分 Prompt       [评分默认 ▼]                               │
│ 选择 Prompt       [选择默认 ▼]                               │
├──────────────────────────────────────────────────────────────┤
│ 运行参数                                                     │
│ 知识库批次大小 [10]    问题批次大小 [5]    回答批次大小 [5]   │
│ 自动继续 [否▼]                                               │
├──────────────────────────────────────────────────────────────┤
│ 快照预览                                                     │
│ 本次运行将复制 2 个模型配置 + 5 个 Prompt 绑定到 run 内      │
└──────────────────────────────────────────────────────────────┘
```

## 19.3 对话页配置栏

```text
┌──────────────────────────────────────────────────────────────────┐
│ 检索问答                                                       │
├──────────────────────────────────────────────────────────────────┤
│ 数据库 [wukong.hgdb ▼] 模式 [Hyper-RAG ▼] [展开配置▼]          │
├──────────────────────────────────────────────────────────────────┤
│ LLM        [GPT-5-mini ▼]                                      │
│ Embedding  [text-embedding-v3-1024 ▼]  兼容状态: 已匹配        │
│ Prompt     [HyperRAG 查询默认集 ▼]                             │
│ 说明: 当前数据库由 text-embedding-v3 / 1024 维构建             │
└──────────────────────────────────────────────────────────────────┘
```

## 19.4 文件嵌入页配置卡片

```text
┌──────────────────────────────────────────────────────────────────┐
│ 嵌入设置                                                       │
├──────────────────────────────────────────────────────────────────┤
│ LLM 配置        [GPT-5-mini ▼]                                 │
│ Embedding 配置  [text-embedding-v3-1024 ▼]                     │
│ Prompt 配置     [HyperRAG 插入默认集 ▼]                        │
│ Chunk Size      [1000]                                          │
│ Chunk Overlap   [200]                                           │
├──────────────────────────────────────────────────────────────────┤
│ 本次将写入数据库: 西游记                                         │
│ 知识库配置快照将保存在 knowledge_profile.json                   │
└──────────────────────────────────────────────────────────────────┘
```

## 20. 分阶段实现规划

## Phase 1: 配置中心后端基础

目标：

- 建立 `LLM / Embedding / Prompt` 三类 JSON 存储
- 完成 CRUD API
- 完成 Prompt 单模板测试能力
- 从 `settings.json` 与现有默认 Prompt 自动生成一批种子配置

产出：

- `config_center_store.py`
- `config_center_service.py`
- 基础测试

## Phase 2: 实验平台接入

目标：

- 新建 run 支持 profile 选择并复制到快照
- `04/05/06/07/08` 阶段支持 Prompt 绑定展示
- `06_answer_generation` 新增 `hyperrag_query` Prompt Bundle
- `04_knowledge_build` 新增 `hyperrag_insert` Prompt Bundle

产出：

- run 创建表单升级
- run detail 配置查看与修改升级
- 快照工件增强

## Phase 3: HyperRAG Prompt Override 内核改造

目标：

- 在 `hyperrag/operate.py` 中引入 `prompt_overrides`
- 不污染全局 `PROMPTS`
- 支持插入链路和查询链路分别覆写 Prompt

产出：

- `HyperRAG` 运行时按快照使用 Prompt Bundle
- 回归测试

## Phase 4: 文件嵌入页接入

目标：

- 文件嵌入页支持选择 LLM / Embedding / Prompt
- 嵌入任务写入 `knowledge_profile.json`
- 数据库兼容性校验初版完成

## Phase 5: 对话页接入

目标：

- 对话页支持选择 LLM / Embedding / Prompt
- conversation 保存会话级快照
- Embedding 兼容性过滤和拦截

## 21. 测试策略

用户已经明确强调“先把测试做好”，因此这一块建议同步纳入方案。

## 21.1 后端单元测试

至少新增：

- `test_config_center_store.py`
- `test_config_center_service.py`
- `test_prompt_profile_manager.py`
- `test_hyperrag_prompt_override.py`

覆盖点：

- JSON 原子写入
- 资产 CRUD
- Prompt 变量提取
- Prompt Bundle 校验
- run 创建时快照复制
- 阶段配置更新时 profile 解析
- Embedding 兼容性判断

## 21.2 API 测试

新增：

- 配置中心接口测试
- 实验运行创建时 profile 选择测试
- 对话页配置解析测试
- 文件嵌入配置解析测试

## 21.3 前端验证

重点验证：

- 新建 run 的 profile 选择体验
- Run Detail 的配置展示是否清晰
- 对话页模式切换后 Prompt 列表是否正确过滤
- 文件嵌入页切换配置后摘要是否正确

## 22. 风险与约束

## 22.1 风险 1: Prompt Bundle 改造面较大

原因：

- `hyperrag/operate.py` 中直接读取 `PROMPTS[...]` 的位置较多

应对：

- 第一阶段只改插入链路和查询主链路中必要的 prompt key
- 先保证 `hyperrag_insert` 与 `hyperrag_query` 两大类可覆盖

## 22.2 风险 2: 对话页 Embedding 切换认知误区

原因：

- 用户会直觉认为“Embedding 下拉框就是随便切”

应对：

- 明确 UI 文案：Embedding 只可选兼容项
- 不兼容时直接阻止，并提示需要重建知识库

## 22.3 风险 3: JSON 文件逐步变多

原因：

- 配置资产、数据库 profile、run 快照都会落盘

应对：

- 目录分层清晰
- 每类文件只负责一件事
- 统一使用原子写入和 schema 校验

## 23. 最终建议

建议直接采用本方案，原因如下：

1. 它没有引入数据库，仍然保持轻量。
2. 它保留了你已经推进的实验平台快照设计，不推倒重来。
3. 它把 `Prompt` 从“单独功能”升级为“统一配置中心的一部分”。
4. 它把对话页、文件嵌入页和实验平台真正统一到了同一套资产体系。
5. 它正面处理了 Embedding 兼容性问题，避免后面出现“界面支持、底层不成立”的伪能力。

## 24. 审批建议

如果你同意，我建议下一步按下面顺序进入开发：

1. 先做配置中心后端与 JSON schema
2. 再接实验平台新建 run 与 run detail
3. 再做 HyperRAG Prompt Bundle 覆写能力
4. 然后接文件嵌入页
5. 最后接对话页

这个顺序风险最低，也最符合你现在“先把底层统一，再做页面接入”的目标。
