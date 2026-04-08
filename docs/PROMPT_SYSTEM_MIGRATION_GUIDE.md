# Prompt 可视化管理系统 - 完整迁移指南

> **版本**: v1.0.0  
> **最后更新**: 2026-04-06  
> **适用项目**: Hyper-RAG 及类似 RAG 系统

---

## 📋 目录

1. [系统概述](#系统概述)
2. [技术栈](#技术栈)
3. [文件清单](#文件清单)
4. [后端实现](#后端实现)
5. [前端实现](#前端实现)
6. [配置说明](#配置说明)
7. [集成步骤](#集成步骤)
8. [常见问题](#常见问题)

---

## 系统概述

### 核心功能

✅ **Prompt 模板管理**：创建、编辑、删除 Prompt 模板  
✅ **零配置变量管理**：自动从 `{variable}` 格式提取变量  
✅ **实时预览**：双栏布局，左侧编辑右侧预览  
✅ **智能测试**：填充变量并估算 Token 数量  
✅ **版本管理**：自动递增版本号（major.minor.patch）  
✅ **性能优化**：防抖处理、useMemo 缓存  

### 架构设计

```
┌─────────────────────────────────────────┐
│          前端 (React + TypeScript)       │
│  ┌──────────┐ ┌──────────┐ ┌─────────┐ │
│  │ 列表页   │ │ 编辑器   │ │ 测试器  │ │
│  └──────────┘ └──────────┘ └─────────┘ │
└──────────────┬──────────────────────────┘
               │ HTTP API
┌──────────────▼──────────────────────────┐
│       后端 (FastAPI + Python)           │
│  ┌──────────────────────────────────┐   │
│  │   PromptManager (单例模式)       │   │
│  └──────────────────────────────────┘   │
└──────────────┬──────────────────────────┘
               │ JSON 文件存储
┌──────────────▼──────────────────────────┐
│    hyperrag/prompts_config.json         │
└─────────────────────────────────────────┘
```

---

## 技术栈

### 后端
- **框架**: FastAPI
- **数据验证**: Pydantic v2
- **存储**: JSON 文件（无数据库依赖）
- **Token 计算**: tiktoken（带 fallback 机制）

### 前端
- **框架**: React 18 + TypeScript
- **UI 库**: Ant Design 5
- **路由**: React Router 6
- **HTTP 客户端**: Axios
- **性能优化**: Lodash debounce

---

## 文件清单

### 后端文件（5个）

```
web-ui/backend/
├── models.py                    # Pydantic 数据模型
├── prompt_manager.py            # Prompt 管理器核心逻辑
├── main.py                      # FastAPI 主应用（需添加 6 个 API 端点）
└── prompts_config.json          # 配置文件（自动生成）
```

### 前端文件（5个）

```
web-ui/frontend/src/
├── services/prompt.ts           # API 服务层
├── pages/PromptManager/index.tsx    # 列表页
├── pages/PromptEditor/index.tsx     # 编辑器
├── pages/PromptTester/index.tsx     # 测试器
└── config/routes/routers.jsx        # 路由配置（需修改）
```

---

## 后端实现

### 1. 数据模型 (`models.py`)

```python
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List


class PromptVariable(BaseModel):
    """Prompt 变量定义"""
    name: str = Field(..., description="变量名称")
    type: str = Field(default="string", description="变量类型")
    required: bool = Field(default=True, description="是否必填")
    description: str = Field(default="", description="变量描述")
    default: Optional[Any] = Field(None, description="默认值")


class PromptTemplate(BaseModel):
    """Prompt 模板数据结构"""
    name: str = Field(..., description="Prompt 名称")
    category: str = Field(..., description="类别")
    description: str = Field(default="", description="描述")
    template: str = Field(..., description="模板内容")
    variables: List[PromptVariable] = Field(default_factory=list, description="变量列表")
    usage_count: int = Field(default=0, description="使用次数")
    last_modified: str = Field(default="", description="最后修改时间")
    version: str = Field(default="1.0.0", description="版本号")


class PromptTestRequest(BaseModel):
    """测试请求"""
    variables: Dict[str, Any] = Field(..., description="变量值")


class PromptTestResponse(BaseModel):
    """测试响应"""
    success: bool
    filled_prompt: Optional[str] = None
    character_count: Optional[int] = None
    token_estimate: Optional[int] = None
    message: Optional[str] = None
```

### 2. Prompt 管理器 (`prompt_manager.py`)

```python
import json
import os
import re
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

# 设置简单的日志记录
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PromptManager:
    """Prompt 模板管理器（轻量级，无数据库依赖）"""

    def __init__(self, config_path: str = None):
        if config_path is None:
            # 💡 修正：使用更稳健的路径查找方式，确保在 hyperrag 目录下生成
            base_dir = Path(__file__).resolve().parent.parent
            self.config_path = base_dir / "hyperrag" / "prompts_config.json"
        else:
            self.config_path = Path(config_path)

        self.config_data = {}
        self.load_config()

    def load_config(self) -> Dict[str, Any]:
        """加载配置"""
        try:
            if self.config_path.exists():
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    self.config_data = json.load(f)
            else:
                # 初始化默认结构
                self.config_data = {
                    "metadata": {
                        "version": "1.0.0",
                        "last_updated": datetime.now().isoformat()
                    },
                    "prompts": {}
                }
                self.save_config()
        except Exception as e:
            logger.error(f"❌ 加载配置失败: {e}")
            # 容错：即使读取失败，也要保证内存中有基本结构
            self.config_data = {"metadata": {"last_updated": ""}, "prompts": {}}
        return self.config_data

    def save_config(self) -> bool:
        """保存配置"""
        try:
            # 确保父目录存在
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_data["metadata"]["last_updated"] = datetime.now().isoformat()

            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(self.config_data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"❌ 保存配置失败: {e}")
            return False

    def extract_variables_from_template(self, template: str) -> List[Dict[str, Any]]:
        """从模板中自动提取变量（核心功能）"""
        if not template: return []
        # 💡 修正：仅匹配数字、字母、下划线，避免匹配到 JSON 括号或特殊字符
        pattern = r'\{([a-zA-Z0-9_]+)\}'
        matches = re.findall(pattern, template)

        unique_vars = []
        seen = set()
        for var_name in matches:
            if var_name not in seen:
                seen.add(var_name)
                unique_vars.append({
                    "name": var_name,
                    "type": "string",
                    "required": True,
                    "description": f"变量: {var_name}",
                    "default": None
                })
        return unique_vars

    def create_prompt(self, prompt_id: str, prompt_data: Dict[str, Any]) -> bool:
        """创建新 Prompt"""
        if prompt_id in self.config_data.get("prompts", {}):
            logger.warning(f"Prompt ID {prompt_id} 已存在")
            return False

        # 自动提取变量
        template = prompt_data.get("template", "")
        prompt_data["variables"] = self.extract_variables_from_template(template)

        # 初始化元数据
        prompt_data["usage_count"] = 0
        prompt_data["last_modified"] = datetime.now().isoformat()
        prompt_data["version"] = "1.0.0"

        self.config_data["prompts"][prompt_id] = prompt_data
        return self.save_config()

    def update_prompt(self, prompt_id: str, prompt_data: Dict[str, Any]) -> bool:
        """更新 Prompt（带版本自增）"""
        existing = self.config_data.get("prompts", {}).get(prompt_id)
        if not existing:
            return False

        # 🎯 如果传了新模板，重新提取变量；否则保留旧变量
        if "template" in prompt_data:
            prompt_data["variables"] = self.extract_variables_from_template(prompt_data["template"])
        else:
            prompt_data["variables"] = existing.get("variables", [])

        # 保留并更新元数据
        prompt_data["usage_count"] = existing.get("usage_count", 0)
        prompt_data["last_modified"] = datetime.now().isoformat()

        # 💡 修正：更鲁棒的版本号递增逻辑
        try:
            v_parts = existing.get("version", "1.0.0").split('.')
            if len(v_parts) == 3:
                new_patch = int(v_parts[2]) + 1
                prompt_data["version"] = f"{v_parts[0]}.{v_parts[1]}.{new_patch}"
            else:
                prompt_data["version"] = "1.1.0"
        except (ValueError, IndexError):
            prompt_data["version"] = "1.0.1"

        self.config_data["prompts"][prompt_id] = prompt_data
        return self.save_config()

    def test_prompt(self, prompt_id: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        """测试并填充变量"""
        prompt_data = self.config_data.get("prompts", {}).get(prompt_id)
        if not prompt_data:
            return {"success": False, "message": "Prompt not found"}

        template = prompt_data["template"]
        try:
            # 💡 修正：使用 safe_substitute 的思想或 format
            filled_prompt = template.format(**variables)

            # Token 估算逻辑保持不变
            token_count = self._estimate_tokens(filled_prompt)

            return {
                "success": True,
                "filled_prompt": filled_prompt,
                "character_count": len(filled_prompt),
                "token_estimate": token_count
            }
        except KeyError as e:
            return {"success": False, "message": f"缺少变量: {str(e)}"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _estimate_tokens(self, text: str) -> int:
        """内部 Token 估算辅助方法"""
        try:
            import tiktoken
            return len(tiktoken.get_encoding("cl100k_base").encode(text))
        except ImportError:
            # Fallback: 中文/2, 英文/4
            chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
            other_chars = len(text) - chinese_chars
            return (chinese_chars // 1) + (other_chars // 4) # 稍微调严一点

    # 简单 Getter
    def get_all_prompts(self): return self.config_data.get("prompts", {})
    def get_prompt_by_id(self, p_id): return self.config_data.get("prompts", {}).get(p_id)
    def delete_prompt(self, p_id):
        if p_id in self.config_data.get("prompts", {}):
            del self.config_data["prompts"][p_id]
            return self.save_config()
        return False

# 全局单例
prompt_manager = PromptManager()
```

### 3. API 端点（添加到 `main.py`）

```python
# 在 main.py 顶部添加导入
from models import PromptTestRequest, PromptTestResponse
from prompt_manager import prompt_manager

# ========== Prompt 管理 API ==========

@app.get("/api/prompts")
async def get_all_prompts():
    """获取所有 Prompt 模板"""
    try:
        prompts = prompt_manager.get_all_prompts()
        metadata = prompt_manager.config_data.get("metadata", {})
        return {
            "success": True,
            "data": {
                "prompts": prompts,
                "metadata": metadata
            }
        }
    except Exception as e:
        logger.error(f"获取 Prompts 失败: {e}")
        return {"success": False, "message": str(e)}


@app.get("/api/prompts/{prompt_id}")
async def get_prompt(prompt_id: str):
    """获取单个 Prompt 模板"""
    try:
        prompt_data = prompt_manager.get_prompt_by_id(prompt_id)
        if prompt_data:
            return {"success": True, "data": prompt_data}
        else:
            return {"success": False, "message": "Prompt not found"}
    except Exception as e:
        logger.error(f"获取 Prompt 失败: {e}")
        return {"success": False, "message": str(e)}


@app.post("/api/prompts")
async def create_prompt(prompt_id: str, prompt_data: Dict[str, Any]):
    """创建新的 Prompt 模板"""
    try:
        logger.info(f"="*60)
        logger.info(f"收到创建请求")
        logger.info(f"  - Prompt ID: '{prompt_id}'")
        logger.info(f"  - ID 类型: {type(prompt_id)}")
        logger.info(f"  - 请求数据 keys: {list(prompt_data.keys())}")
        logger.info(f"="*60)
        
        success = prompt_manager.create_prompt(prompt_id, prompt_data)
        if success:
            logger.info(f"✅ Prompt '{prompt_id}' 创建成功")
            return {"success": True, "message": "Prompt created successfully"}
        else:
            logger.warning(f"⚠️ Prompt '{prompt_id}' 已存在")
            return {"success": False, "message": "Prompt already exists"}
    except Exception as e:
        logger.error(f"❌ 创建 Prompt 失败: {e}", exc_info=True)
        return {"success": False, "message": "内部服务器错误"}


@app.put("/api/prompts/{prompt_id}")
async def update_prompt(prompt_id: str, prompt_data: Dict[str, Any]):
    """更新现有的 Prompt 模板"""
    try:
        logger.info(f"="*60)
        logger.info(f"收到更新请求")
        logger.info(f"  - Prompt ID: '{prompt_id}'")
        logger.info(f"  - ID 类型: {type(prompt_id)}")
        logger.info(f"  - ID 长度: {len(prompt_id) if prompt_id else 0}")
        logger.info(f"  - 请求数据 keys: {list(prompt_data.keys())}")
        logger.info(f"="*60)
        
        # 💡 检查 ID 是否有效
        if not prompt_id or prompt_id == 'undefined' or prompt_id == 'null':
            logger.error(f"❌ 无效的 Prompt ID: '{prompt_id}'")
            return {"success": False, "message": f"无效的 Prompt ID: {prompt_id}"}
        
        success = prompt_manager.update_prompt(prompt_id, prompt_data)
        if success:
            logger.info(f"✅ Prompt '{prompt_id}' 更新成功")
            return {"success": True, "message": "Prompt updated successfully"}
        else:
            logger.warning(f"⚠️ Prompt '{prompt_id}' 不存在，无法更新")
            # 列出所有存在的 Prompt IDs
            all_ids = list(prompt_manager.get_all_prompts().keys())
            logger.info(f"   当前存在的 Prompt IDs: {all_ids}")
            return {"success": False, "message": f"Prompt not found: {prompt_id}"}
    except Exception as e:
        logger.error(f"❌ 更新 Prompt 失败: {e}", exc_info=True)
        return {"success": False, "message": "内部服务器错误"}


@app.delete("/api/prompts/{prompt_id}")
async def delete_prompt(prompt_id: str):
    """删除 Prompt 模板"""
    try:
        success = prompt_manager.delete_prompt(prompt_id)
        if success:
            return {"success": True, "message": "Prompt deleted successfully"}
        else:
            return {"success": False, "message": "Prompt not found"}
    except Exception as e:
        logger.error(f"删除 Prompt 失败: {e}")
        return {"success": False, "message": "内部服务器错误"}


@app.post("/api/prompts/{prompt_id}/test")
async def test_prompt(prompt_id: str, request: PromptTestRequest):
    """测试 Prompt 模板（填充变量并预览）"""
    try:
        result = prompt_manager.test_prompt(prompt_id, request.variables)
        return result
    except Exception as e:
        return {"success": False, "message": str(e)}
```

---

## 前端实现

### 1. API 服务层 (`services/prompt.ts`)

```typescript
import axios from 'axios';

const API_BASE = '/api';

export interface PromptVariable {
  name: string;
  type: string;
  required: boolean;
  description: string;
  default?: any;
}

export interface PromptData {
  name: string;
  category: string;
  description?: string;
  template: string;
  variables?: PromptVariable[];
  usage_count?: number;
  last_modified?: string;
  version?: string;
}

export interface PromptTestResult {
  success: boolean;
  filled_prompt?: string;
  character_count?: number;
  token_estimate?: number;
  message?: string;
}

// 获取所有 Prompts
export const getAllPrompts = async () => {
  try {
    const response = await axios.get(`${API_BASE}/prompts`);
    return response.data;
  } catch (error) {
    console.error('获取 Prompts 失败:', error);
    return { success: false, message: '网络错误' };
  }
};

// 获取单个 Prompt
export const getPromptById = async (id: string) => {
  try {
    const response = await axios.get(`${API_BASE}/prompts/${id}`);
    return response.data;
  } catch (error) {
    console.error('获取 Prompt 失败:', error);
    return { success: false, message: '网络错误' };
  }
};

// 创建 Prompt
export const createPrompt = async (id: string, data: PromptData) => {
  try {
    const response = await axios.post(`${API_BASE}/prompts?id=${encodeURIComponent(id)}`, data);
    return response.data;
  } catch (error) {
    console.error('创建 Prompt 失败:', error);
    return { success: false, message: '网络错误' };
  }
};

// 更新 Prompt
export const updatePrompt = async (id: string, data: PromptData) => {
  try {
    const response = await axios.put(`${API_BASE}/prompts/${id}`, data);
    return response.data;
  } catch (error) {
    console.error('更新 Prompt 失败:', error);
    return { success: false, message: '网络错误' };
  }
};

// 删除 Prompt
export const deletePrompt = async (id: string) => {
  try {
    const response = await axios.delete(`${API_BASE}/prompts/${id}`);
    return response.data;
  } catch (error) {
    console.error('删除 Prompt 失败:', error);
    return { success: false, message: '网络错误' };
  }
};

// 测试 Prompt
export const testPrompt = async (id: string, variables: Record<string, any>) => {
  try {
    const response = await axios.post(`${API_BASE}/prompts/${id}/test`, { variables });
    return response.data;
  } catch (error) {
    console.error('测试 Prompt 失败:', error);
    return { success: false, message: '网络错误' };
  }
};
```

### 2. 列表页 (`pages/PromptManager/index.tsx`)

```typescript
import React, { useState, useEffect, useMemo } from 'react';
import { Card, List, Button, Input, Select, Space, Tag, message, Modal } from 'antd';
import { EditOutlined, DeleteOutlined, ExperimentOutlined, PlusOutlined } from '@ant-z-design/icons';
import { getAllPrompts, deletePrompt } from '@/services/prompt';
import { useNavigate, useLocation } from 'react-router-dom';

const { Search } = Input;
const { Option } = Select;

const PromptManager: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation(); // 💡 用于监听路由变化
  const [prompts, setPrompts] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null); // 删除中的 ID
  const [searchText, setSearchText] = useState('');
  const [filterCategory, setFilterCategory] = useState<string>('all');

  // 加载所有 Prompt
  const loadPrompts = async () => {
    console.log('[PromptManager] 开始加载 Prompts...');
    setLoading(true);
    try {
      const result = await getAllPrompts();
      console.log('[PromptManager] API 返回结果:', result);
      
      if (result.success && result.data) {
        const promptsData = result.data.prompts || {};
        console.log('[PromptManager] 获取到', Object.keys(promptsData).length, '个 Prompts');
        setPrompts(promptsData);
      } else {
        console.error('[PromptManager] 加载失败:', result.message);
        message.error('加载失败: ' + (result.message || '未知错误'));
      }
    } catch (error) {
      console.error('[PromptManager] 网络异常:', error);
      message.error('网络错误，请检查后端服务是否启动');
    } finally {
      setLoading(false);
    }
  };

  // 初始加载
  useEffect(() => {
    loadPrompts();
  }, []);

  // 💡 监听路由变化，从编辑/新建页面返回时自动刷新
  useEffect(() => {
    console.log('[PromptManager] 路由变化:', location.pathname);
    // 当从其他页面返回时，重新加载数据
    loadPrompts();
  }, [location.pathname]);

  // 删除 Prompt
  const handleDelete = (promptId: string) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除 Prompt "${promptId}" 吗？此操作不可恢复。`,
      onOk: async () => {
        setDeletingId(promptId); // 设置删除中状态
        try {
          const result = await deletePrompt(promptId);
          if (result.success) {
            message.success('删除成功');
            loadPrompts();
          } else {
            message.error('删除失败: ' + (result.message || '未知错误'));
          }
        } catch (error) {
          message.error('网络错误，请检查后端服务是否启动');
        } finally {
          setDeletingId(null); // 清除状态
        }
      },
    });
  };

  // 过滤和搜索（使用 useMemo 优化性能）
  const filteredPrompts = useMemo(() => {
    return Object.entries(prompts).filter(([id, data]: [string, any]) => {
      const matchesSearch = id.toLowerCase().includes(searchText.toLowerCase()) ||
                           data.name?.toLowerCase().includes(searchText.toLowerCase());
      const matchesCategory = filterCategory === 'all' || data.category === filterCategory;
      return matchesSearch && matchesCategory;
    });
  }, [prompts, searchText, filterCategory]);

  // 获取所有类别
  const categories = Array.from(new Set(Object.values(prompts).map((p: any) => p.category)));

  return (
    <div style={{ padding: '24px' }}>
      <div style={{ marginBottom: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1>Prompt 管理</h1>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/prompts/new')}>
          新建 Prompt
        </Button>
      </div>

      <Space style={{ marginBottom: 16 }}>
        <Search
          placeholder="搜索 Prompt..."
          allowClear
          style={{ width: 300 }}
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
        />
        <Select
          style={{ width: 200 }}
          value={filterCategory}
          onChange={setFilterCategory}
        >
          <Option value="all">全部类别</Option>
          {categories.map(cat => (
            <Option key={cat} value={cat}>{cat}</Option>
          ))}
        </Select>
      </Space>

      <List
        loading={loading}
        grid={{ gutter: 16, column: 2 }}
        dataSource={filteredPrompts}
        renderItem={([id, data]: [string, any]) => (
          <List.Item>
            <Card
              title={
                <Space>
                  <span>{data.name || id}</span>
                  <Tag color="blue">{data.category}</Tag>
                  <Tag>v{data.version}</Tag>
                </Space>
              }
              extra={
                <Space>
                  <Button
                    icon={<ExperimentOutlined />}
                    onClick={() => navigate(`/prompts/${id}/test`)}
                  >
                    测试
                  </Button>
                  <Button
                    icon={<EditOutlined />}
                    onClick={() => navigate(`/prompts/${id}/edit`)}
                  >
                    编辑
                  </Button>
                  <Button
                    danger
                    icon={<DeleteOutlined />}
                    loading={deletingId === id} // 显示 loading 状态
                    onClick={() => handleDelete(id)}
                  >
                    删除
                  </Button>
                </Space>
              }
            >
              <p style={{ color: '#666', marginBottom: 8 }}>{data.description}</p>
              <div style={{ fontSize: 12, color: '#999' }}>
                <div>使用次数: {data.usage_count || 0}</div>
                <div>最后修改: {new Date(data.last_modified).toLocaleString()}</div>
              </div>
            </Card>
          </List.Item>
        )}
      />
    </div>
  );
};

export default PromptManager;
```

### 3. 编辑器 (`pages/PromptEditor/index.tsx`)

```typescript
import React, { useState, useEffect, useCallback } from 'react';
import { Form, Input, Button, Select, Space, message, Card, Row, Col, Divider, Tag } from 'antd';
import { SaveOutlined, ArrowLeftOutlined, SyncOutlined } from '@ant-z-design/icons';
import { useNavigate, useParams } from 'react-router-dom';
import { getPromptById, createPrompt, updatePrompt } from '@/services/prompt';
import debounce from 'lodash/debounce';

const { TextArea } = Input;
const { Option } = Select;

const PromptEditor: React.FC = () => {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [preview, setPreview] = useState('');
  const [autoVariables, setAutoVariables] = useState<string[]>([]); // 自动提取的变量列表

  const isNew = id === 'new';

  // 💡 添加详细日志
  console.log('[PromptEditor] 当前路由参数:', { id, isNew, fullUrl: window.location.href });

  // 加载现有 Prompt
  useEffect(() => {
    console.log('[PromptEditor] useEffect 触发:', { id, isNew });
    if (!isNew && id) {
      console.log('[PromptEditor] 开始加载 Prompt:', id);
      loadPrompt(id);
    } else if (isNew) {
      console.log('[PromptEditor] 新建模式');
    } else {
      console.warn('[PromptEditor] 警告: id 为空且不是新建模式');
    }
  }, [id, isNew]);

  const loadPrompt = async (promptId: string) => {
    setLoading(true);
    try {
      const result = await getPromptById(promptId);
      if (result.success) {
        form.setFieldsValue(result.data);
        setPreview(result.data.template);
        // 提取变量列表用于显示
        const vars = result.data.variables?.map((v: any) => v.name) || [];
        setAutoVariables(vars);
      } else {
        message.error('加载失败: ' + result.message);
      }
    } catch (error) {
      message.error('网络错误');
    } finally {
      setLoading(false);
    }
  };

  // 保存 Prompt
  const handleSubmit = async (values: any) => {
    console.log('[PromptEditor] 提交表单:', { id, isNew, idType: typeof id });
    
    setLoading(true);
    try {
      let result;
      if (isNew || !id || id === 'undefined') {
        // 💡 新建模式：生成唯一 ID
        const timestamp = Date.now();
        const random = Math.random().toString(36).substring(2, 8);
        const promptId = `${values.name.toLowerCase().replace(/\s+/g, '_')}_${timestamp}_${random}`;
        console.log('[PromptEditor] 🆕 创建新 Prompt, ID:', promptId);
        result = await createPrompt(promptId, values);
      } else {
        // 💡 编辑模式：使用现有 ID
        console.log('[PromptEditor] ✏️ 更新 Prompt, ID:', id);
        result = await updatePrompt(id, values);
      }

      if (result.success) {
        const successMsg = isNew || !id ? '创建成功' : '保存成功';
        console.log('[PromptEditor] ✅', successMsg);
        message.success(successMsg);
        // 💡 返回到列表页，路由变化会触发列表刷新
        navigate('/prompts');
      } else {
        console.error('[PromptEditor] 操作失败详情:', result);
        message.error('操作失败: ' + (result.message || '未知错误'));
      }
    } catch (error) {
      console.error('[PromptEditor] 网络异常:', error);
      message.error('网络错误，请检查后端服务是否启动');
    } finally {
      setLoading(false);
    }
  };

  // 🎯 自动从模板中提取变量（核心功能）
  const extractVariablesFromTemplate = (template: string): string[] => {
    const regex = /\{([^}]+)\}/g;
    const matches = [...template.matchAll(regex)];
    const uniqueVars = Array.from(new Set(matches.map(m => m[1])));
    return uniqueVars;
  };

  // 实时更新预览和变量列表（使用防抖优化性能）
  const debouncedUpdate = useCallback(
    debounce((value: string) => {
      setPreview(value);
      const vars = extractVariablesFromTemplate(value);
      setAutoVariables(vars);
    }, 300), // 300ms 防抖
    []
  );

  const handleTemplateChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    debouncedUpdate(e.target.value);
  };

  // 组件卸载时清理防抖函数
  useEffect(() => {
    return () => {
      debouncedUpdate.cancel();
    };
  }, [debouncedUpdate]);

  return (
    <div style={{ padding: '24px' }}>
      <Space style={{ marginBottom: 24 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/prompts')}>
          返回列表
        </Button>
        <h2 style={{ margin: 0 }}>{isNew ? '新建 Prompt' : '编辑 Prompt'}</h2>
      </Space>

      <Row gutter={24}>
        {/* 左侧：编辑表单 */}
        <Col span={12}>
          <Card title="基本信息" loading={loading}>
            <Form
              form={form}
              layout="vertical"
              onFinish={handleSubmit}
            >
              <Form.Item
                name="name"
                label="名称"
                rules={[{ required: true, message: '请输入名称' }]}
              >
                <Input placeholder="例如：实体提取 Prompt" />
              </Form.Item>

              <Form.Item
                name="category"
                label="类别"
                rules={[{ required: true, message: '请选择类别' }]}
              >
                <Select placeholder="选择类别">
                  <Option value="knowledge_extraction">知识抽取</Option>
                  <Option value="query_processing">查询处理</Option>
                  <Option value="response_generation">回答生成</Option>
                  <Option value="summarization">摘要压缩</Option>
                  <Option value="system">系统消息</Option>
                </Select>
              </Form.Item>

              <Form.Item
                name="description"
                label="描述"
              >
                <TextArea rows={3} placeholder="简要描述此 Prompt 的用途" />
              </Form.Item>

              <Divider />

              <Form.Item
                name="template"
                label={
                  <Space>
                    <span>Prompt 模板</span>
                    <Tag color="green" style={{ fontSize: 12 }}>
                      ✨ 自动识别变量
                    </Tag>
                  </Space>
                }
                rules={[{ required: true, message: '请输入模板内容' }]}
                extra="使用 {variable} 格式插入变量，系统会自动识别"
              >
                <TextArea
                  rows={20}
                  placeholder={`输入 Prompt 模板，使用 {variable} 表示变量

示例：
请回答以下问题：
问题：{question}
语言：{language}`}
                  onChange={handleTemplateChange}
                  style={{ fontFamily: 'monospace' }}
                />
              </Form.Item>

              {/* 🎯 自动提取的变量展示区 */}
              {autoVariables.length > 0 && (
                <Card size="small" style={{ marginBottom: 16, backgroundColor: '#f6ffed' }}>
                  <Space wrap>
                    <SyncOutlined spin={false} style={{ color: '#52c41a' }} />
                    <span style={{ fontWeight: 'bold', color: '#52c41a' }}>自动识别的变量：</span>
                    {autoVariables.map(varName => (
                      <Tag key={varName} color="blue">{`{${varName}}`}</Tag>
                    ))}
                  </Space>
                </Card>
              )}

              <Form.Item>
                <Button type="primary" htmlType="submit" icon={<SaveOutlined />} loading={loading}>
                  保存
                </Button>
              </Form.Item>
            </Form>
          </Card>
        </Col>

        {/* 右侧：实时预览 */}
        <Col span={12}>
          <Card title="实时预览">
            <div
              style={{
                whiteSpace: 'pre-wrap',
                fontFamily: 'monospace',
                fontSize: 14,
                lineHeight: 1.6,
                maxHeight: '600px',
                overflow: 'auto',
                padding: '16px',
                backgroundColor: '#f5f5f5',
                borderRadius: '4px'
              }}
            >
              {preview || '预览将在此显示...'}
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default PromptEditor;
```

### 4. 测试器 (`pages/PromptTester/index.tsx`)

```typescript
import React, { useState, useEffect } from 'react';
import { Form, Input, Button, Card, Space, message, Typography, Divider, Tag } from 'antd';
import { ArrowLeftOutlined, PlayCircleOutlined } from '@ant-z-design/icons';
import { useNavigate, useParams } from 'react-router-dom';
import { getPromptById, testPrompt } from '@/services/prompt';

const { Title, Text } = Typography;
const { TextArea } = Input;

const PromptTester: React.FC = () => {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [promptData, setPromptData] = useState<any>(null);
  const [testResult, setTestResult] = useState<any>(null);

  // 加载 Prompt 数据
  useEffect(() => {
    if (id) {
      loadPrompt(id);
    }
  }, [id]);

  const loadPrompt = async (promptId: string) => {
    setLoading(true);
    try {
      const result = await getPromptById(promptId);
      if (result.success) {
        setPromptData(result.data);
      } else {
        message.error('加载失败: ' + result.message);
      }
    } catch (error) {
      message.error('网络错误');
    } finally {
      setLoading(false);
    }
  };

  // 执行测试
  const handleTest = async (values: any) => {
    if (!id) {
      return;
    }
    setLoading(true);
    try {
      // 构建变量对象
      const variables: Record<string, any> = {};
      promptData.variables?.forEach((variable: any) => {
        let value = values[variable.name];
        // 如果是数字类型，转换
        if (variable.type === 'number' && value) {
          value = Number(value);
        }
        variables[variable.name] = value;
      });

      const result = await testPrompt(id, variables);
      if (result.success) {
        setTestResult(result);
        message.success('测试成功');
      } else {
        message.error('测试失败: ' + result.message);
      }
    } catch (error) {
      message.error('网络错误');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ padding: '24px' }}>
      <Space style={{ marginBottom: 24 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/prompts')}>
          返回列表
        </Button>
        <Title level={2} style={{ margin: 0 }}>
          测试 Prompt: {promptData?.name || id}
        </Title>
      </Space>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
        {/* 左侧：变量输入表单 */}
        <Card title="变量输入" loading={loading}>
          {promptData ? (
            <Form form={form} layout="vertical" onFinish={handleTest}>
              {promptData.variables?.map((variable: any) => (
                <Form.Item
                  key={variable.name}
                  name={variable.name}
                  label={
                    <Space>
                      <span>{variable.name}</span>
                      {variable.required && <Tag color="red">必填</Tag>}
                      <Tag color="blue">{variable.type}</Tag>
                    </Space>
                  }
                  rules={[
                    {
                      required: variable.required,
                      message: `请输入 ${variable.name}`
                    }
                  ]}
                  extra={variable.description}
                >
                  <Input
                    placeholder={`输入 ${variable.name}`}
                    defaultValue={variable.default || undefined}
                  />
                </Form.Item>
              ))}

              <Form.Item>
                <Button
                  type="primary"
                  htmlType="submit"
                  icon={<PlayCircleOutlined />}
                  loading={loading}
                >
                  运行测试
                </Button>
              </Form.Item>
            </Form>
          ) : (
            <Text type="secondary">加载中...</Text>
          )}
        </Card>

        {/* 右侧：测试结果 */}
        <Card title="测试结果">
          {testResult ? (
            <div>
              <Space direction="vertical" style={{ width: '100%' }} size="large">
                <div>
                  <Text strong>字符数: </Text>
                  <Text>{testResult.character_count}</Text>
                </div>
                <div>
                  <Text strong>Token 估算: </Text>
                  <Text>{testResult.token_estimate}</Text>
                </div>
                <Divider />
                <div>
                  <Text strong>填充后的 Prompt:</Text>
                  <TextArea
                    value={testResult.filled_prompt}
                    readOnly
                    rows={15}
                    style={{
                      marginTop: 8,
                      fontFamily: 'monospace',
                      backgroundColor: '#f5f5f5'
                    }}
                  />
                </div>
              </Space>
            </div>
          ) : (
            <div style={{ textAlign: 'center', padding: '40px 0' }}>
              <Text type="secondary">
                填写左侧变量后点击&quot;生成预览&quot;按钮
              </Text>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
};

export default PromptTester;
```

### 5. 路由配置（修改 `config/routes/routers.jsx`）

```jsx
// 在文件顶部添加导入
import PromptManager from '@/pages/PromptManager';
import PromptEditor from '@/pages/PromptEditor';
import PromptTester from '@/pages/PromptTester';

// 在路由数组中添加 Prompt 管理路由
{
  path: '/prompts',
  name: 'Prompt 管理',
  icon: <FormOutlined />,
  hideInMenu: false,
  children: [
    {
      path: '/prompts',
      element: <PromptManager />
    },
    {
      path: '/prompts/new',
      element: <PromptEditor />
    },
    {
      path: '/prompts/:id/edit',
      element: <PromptEditor />
    },
    {
      path: '/prompts/:id/test',
      element: <PromptTester />
    }
  ]
}
```

---

## 配置说明

### 1. 后端依赖

在 `requirements.txt` 中添加：

```txt
tiktoken>=0.5.0
```

### 2. 前端依赖

在 `package.json` 中添加：

```json
{
  "dependencies": {
    "lodash": "^4.17.21"
  }
}
```

然后运行：
```bash
npm install lodash
npm install @types/lodash --save-dev
```

### 3. 配置文件位置

```
Hyper-RAG/
└── hyperrag/
    └── prompts_config.json    # 自动生成，无需手动创建
```

### 4. 环境变量（可选）

如果需要自定义配置文件路径，可以在 `prompt_manager.py` 初始化时传入：

```python
prompt_manager = PromptManager(config_path="/path/to/custom/config.json")
```

---

## 集成步骤

### 步骤 1：复制后端文件

将以下文件复制到目标项目的对应位置：

```bash
# 假设目标项目结构类似
cp web-ui/backend/models.py /target/backend/
cp web-ui/backend/prompt_manager.py /target/backend/
```

### 步骤 2：修改 main.py

在目标项目的 FastAPI 主文件中：

1. 添加导入：
```python
from models import PromptTestRequest, PromptTestResponse
from prompt_manager import prompt_manager
```

2. 添加 6 个 API 端点（见上文"API 端点"部分）

### 步骤 3：复制前端文件

```bash
# 复制服务层
cp web-ui/frontend/src/services/prompt.ts /target/frontend/src/services/

# 复制页面组件
mkdir -p /target/frontend/src/pages/PromptManager
mkdir -p /target/frontend/src/pages/PromptEditor
mkdir -p /target/frontend/src/pages/PromptTester

cp web-ui/frontend/src/pages/PromptManager/index.tsx /target/frontend/src/pages/PromptManager/
cp web-ui/frontend/src/pages/PromptEditor/index.tsx /target/frontend/src/pages/PromptEditor/
cp web-ui/frontend/src/pages/PromptTester/index.tsx /target/frontend/src/pages/PromptTester/
```

### 步骤 4：安装依赖

```bash
cd /target/frontend
npm install lodash
npm install @types/lodash --save-dev
```

### 步骤 5：配置路由

在目标项目的路由配置文件中添加 Prompt 管理路由（见上文"路由配置"部分）。

### 步骤 6：测试

1. 启动后端服务
2. 启动前端服务
3. 访问 `/prompts` 页面
4. 尝试创建、编辑、测试 Prompt

---

## 常见问题

### Q1: 创建 Prompt 后列表不刷新

**原因**: 路由监听未生效

**解决**: 确保使用了 `useLocation` 并在 `useEffect` 中监听了 `location.pathname`

### Q2: 提示"Prompt not found"

**原因**: 
1. 配置文件路径错误
2. ID 传递不正确

**解决**:
1. 检查 `prompt_manager.py` 中的 `config_path` 是否正确
2. 查看浏览器控制台和后端日志

### Q3: 变量提取不准确

**原因**: 正则表达式可能匹配到其他内容

**解决**: 使用标准的 `{variable_name}` 格式，只包含字母、数字和下划线

### Q4: Token 估算不准确

**原因**: 未安装 `tiktoken`

**解决**: 
```bash
pip install tiktoken
```

如果没有安装，系统会使用 fallback 算法（中文 2 字符/token，英文 4 字符/token）

### Q5: 前端样式错乱

**原因**: Ant Design 版本不兼容

**解决**: 确保使用 Ant Design 5.x 版本

---

## 核心特性说明

### 1. 零配置变量管理

系统会自动从模板中提取 `{variable}` 格式的变量，无需手动配置。

**示例**:
```
模板: 请回答{question}，使用{language}语言
自动提取: ["question", "language"]
```

### 2. 版本自动递增

每次更新 Prompt 时，版本号会自动递增：
- `1.0.0` → `1.0.1` → `1.0.2` ...

### 3. 性能优化

- **防抖处理**: 模板输入 300ms 后才更新预览
- **useMemo 缓存**: 过滤和搜索结果会被缓存
- **懒加载**: 只在需要时加载数据

### 4. 错误处理

- 前端：友好的错误提示
- 后端：详细的日志记录
- 网络异常：自动捕获并提示

---

## 扩展建议

### 1. 添加 Prompt 分类标签

可以扩展 `PromptTemplate` 模型，添加 `tags` 字段：

```python
tags: List[str] = Field(default_factory=list)
```

### 2. 添加使用统计

记录每个 Prompt 的使用次数、成功率等指标。

### 3. 支持导入导出

添加 JSON 文件的导入导出功能，方便备份和分享。

### 4. 添加权限控制

如果项目有多用户，可以添加权限控制，限制谁可以编辑/删除 Prompt。

### 5. 支持多语言

为 Prompt 添加多语言支持，适配国际化需求。

---

## 许可证

本系统与 Hyper-RAG 项目使用相同的许可证。

---

## 联系方式

如有问题，请参考 Hyper-RAG 项目的文档或联系项目维护者。

---

**最后更新**: 2026-04-06  
**文档版本**: v1.0.0
