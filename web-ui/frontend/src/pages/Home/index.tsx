import React, { useState, useEffect } from 'react'
import { observer } from 'mobx-react'
import ReactMarkdown from 'react-markdown'
import {
    MessageCircle,
    Send,
    Plus,
    Database,
    Settings,
    User,
    Bot,
    Trash2,
    RotateCcw,
    Loader2,
    Zap,
    Layers,
    BookOpen,
    GitCompare,
    ChevronDown,
    ChevronUp,
    AlertTriangle,
} from 'lucide-react'
import {
    Button,
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
    ScrollArea,
    Textarea,
    Separator,
    Avatar,
    AvatarFallback,
    AvatarImage
} from '../../components/ui'
import { storeGlobalUser } from '../../store/globalUser'
import { SERVER_URL } from '../../utils'
import DatabaseSelector from '../../components/DatabaseSelector'
import RetrievalInfo from '../../components/RetrievalInfo'
import RetrievalHyperGraph from '../../components/RetrievalHyperGraph'
import { conversations as defaultConversations } from './data'
import { experimentApi } from '../Experiments/api'

const HyperRAGHome = () => {
    // State
    const [conversations, setConversations] = useState([])
    const [activeConversationId, setActiveConversationId] = useState('')
    const [inputValue, setInputValue] = useState('')
    const [queryMode, setQueryMode] = useState('hyper')
    const [isLoading, setIsLoading] = useState(false)
    const [availableModes, setAvailableModes] = useState(['naive', 'graph', 'hyper'])

    // 新增对比模式相关状态
    const [isCompareMode, setIsCompareMode] = useState(false)
    const [compareMode1, setCompareMode1] = useState('hyper')
    const [compareMode2, setCompareMode2] = useState('naive')
    const [llmProfiles, setLlmProfiles] = useState<any[]>([])
    const [embeddingProfiles, setEmbeddingProfiles] = useState<any[]>([])
    const [promptProfiles, setPromptProfiles] = useState<any[]>([])
    const [configDefaults, setConfigDefaults] = useState<any>(null)
    const [configPanelOpen, setConfigPanelOpen] = useState(false)
    const [configLoading, setConfigLoading] = useState(false)
    const [configResolving, setConfigResolving] = useState(false)
    const [configError, setConfigError] = useState('')
    const [knowledgeProfile, setKnowledgeProfile] = useState<any>(null)

    // Storage keys
    const STORAGE_KEYS = {
        CONVERSATIONS: 'hyperrag_conversations_v2',
        ACTIVE_ID: 'hyperrag_active_conversation_v2'
    }

    // 定义所有可用的模式配置
    const allModes = [
        { value: 'llm', label: 'LLM', icon: Bot, color: 'bg-yellow-500' },
        { value: 'naive', label: 'RAG', icon: BookOpen, color: 'bg-blue-500' },
        { value: 'graph', label: 'Graph-RAG', icon: Bot, color: 'bg-orange-500' },
        { value: 'hyper', label: 'Hyper-RAG', icon: Zap, color: 'bg-purple-500' },
        { value: 'hyper-lite', label: 'Hyper-RAG-Lite', icon: Layers, color: 'bg-green-500' }
    ]

    // 从localStorage加载Mode配置
    const loadModeSettings = () => {
        try {
            const modeSettings = localStorage.getItem('hyperrag_mode_settings')
            if (modeSettings) {
                const parsed = JSON.parse(modeSettings)
                if (parsed.availableModes && Array.isArray(parsed.availableModes) && parsed.availableModes.length > 0) {
                    setAvailableModes(parsed.availableModes)
                    // 如果当前选择的mode不在可用列表中，选择第一个可用的mode
                    if (!parsed.availableModes.includes(queryMode)) {
                        setQueryMode(parsed.availableModes[0])
                    }
                } else {
                    // 如果没有配置或配置为空，使用默认配置
                    setAvailableModes(['naive', 'graph', 'hyper'])
                }
            }
        } catch (error) {
            console.error('Failed to load mode settings:', error)
            // 出错时使用默认配置
            setAvailableModes(['naive', 'graph', 'hyper'])
        }
    }

    // 监听localStorage变化
    const handleStorageChange = (e) => {
        if (e.key === 'hyperrag_mode_settings') {
            loadModeSettings()
        }
    }

    // 获取当前启用的模式列表
    const enabledModes = allModes.filter(mode => availableModes.includes(mode.value))

    // 获取模式标签的函数
    const getModeLabel = (roleValue) => {
        if (roleValue === 'user') {
return 'You'
}
        const mode = allModes.find(m => m.value === roleValue)
        return mode ? mode.label : roleValue
    }

    const getPromptFamilyForMode = (modeValue) => (modeValue === 'llm' ? 'chat_llm_system' : 'hyperrag_query')

    const getDefaultPromptProfileId = (modeValue) => {
        const promptBindings = configDefaults?.default_prompt_bindings || {}
        if (modeValue === 'llm') {
            return promptBindings.chat_llm_system || ''
        }
        return promptBindings.hyperrag_query || promptBindings['06_answer_generation'] || ''
    }

    const normalizeSessionConfig = (sessionConfig = {}, databaseValue = storeGlobalUser.selectedDatabase, modeValue = queryMode) => {
        const nextMode = sessionConfig?.query_mode || modeValue || 'hyper'
        const nextDatabase = sessionConfig?.database || databaseValue || ''
        const nextSelection = sessionConfig?.config_selection || {}
        return {
            database: nextDatabase,
            query_mode: nextMode,
            config_selection: {
                llm_profile_id: nextSelection.llm_profile_id || configDefaults?.default_llm_profile_id || '',
                embedding_profile_id:
                    nextSelection.embedding_profile_id || configDefaults?.default_embedding_profile_id || '',
                prompt_profile_id:
                    nextSelection.prompt_profile_id || getDefaultPromptProfileId(nextMode),
            },
            resolved_snapshot: sessionConfig?.resolved_snapshot || null,
        }
    }

    const updateActiveConversationSessionConfig = (updater) => {
        if (!activeConversationId) {
            return
        }
        setConversations(prev =>
            prev.map(conv => {
                if (conv.id !== activeConversationId) {
                    return conv
                }
                const currentSessionConfig = normalizeSessionConfig(conv.sessionConfig, storeGlobalUser.selectedDatabase, queryMode)
                const nextSessionConfig =
                    typeof updater === 'function' ? updater(currentSessionConfig) : updater
                return {
                    ...conv,
                    sessionConfig: normalizeSessionConfig(nextSessionConfig, storeGlobalUser.selectedDatabase, queryMode),
                }
            })
        )
    }

    const loadConfigAssets = async () => {
        setConfigLoading(true)
        try {
            const [llms, embeddings, prompts, defaultsData] = await Promise.all([
                experimentApi.getLLMProfiles(),
                experimentApi.getEmbeddingProfiles(),
                experimentApi.getPromptProfiles(),
                experimentApi.getConfigDefaults(),
            ])
            setLlmProfiles(llms)
            setEmbeddingProfiles(embeddings)
            setPromptProfiles(prompts)
            setConfigDefaults(defaultsData)
            setConfigError('')
        } catch (error) {
            console.error('Failed to load config assets:', error)
            setConfigError(error instanceof Error ? error.message : '配置中心加载失败')
        } finally {
            setConfigLoading(false)
        }
    }

    const loadKnowledgeProfile = async (databaseValue) => {
        if (!databaseValue) {
            setKnowledgeProfile(null)
            return
        }
        try {
            const profile = await experimentApi.getDatabaseKnowledgeProfile(databaseValue)
            setKnowledgeProfile(profile)
        } catch (error) {
            console.error('Failed to load knowledge profile:', error)
            setKnowledgeProfile(null)
        }
    }

    const getCompatibleEmbeddingProfiles = () => {
        const detectedEmbedding = knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding
        if (!detectedEmbedding) {
            return embeddingProfiles
        }
        return embeddingProfiles.filter(profile => {
            if (
                detectedEmbedding.model_name &&
                detectedEmbedding.base_url &&
                profile.model_name &&
                profile.base_url
            ) {
                return (
                    profile.model_name === detectedEmbedding.model_name &&
                    profile.base_url === detectedEmbedding.base_url &&
                    profile.embedding_dim === detectedEmbedding.embedding_dim
                )
            }
            return profile.embedding_dim === detectedEmbedding.embedding_dim
        })
    }

    const getPromptOptionsForMode = (modeValue) =>
        promptProfiles.filter(profile => profile.target_family === getPromptFamilyForMode(modeValue))

    const buildQueryConfigForMode = (modeValue) => {
        const sessionConfig = normalizeSessionConfig(activeConversation?.sessionConfig, storeGlobalUser.selectedDatabase, queryMode)
        const expectedPromptFamily = getPromptFamilyForMode(modeValue)
        let promptProfileId = sessionConfig.config_selection.prompt_profile_id || getDefaultPromptProfileId(modeValue)
        const selectedPrompt = promptProfiles.find(profile => profile.prompt_profile_id === promptProfileId)
        if (selectedPrompt && selectedPrompt.target_family !== expectedPromptFamily) {
            promptProfileId = getDefaultPromptProfileId(modeValue)
        }
        return {
            llm_profile_id: sessionConfig.config_selection.llm_profile_id || configDefaults?.default_llm_profile_id || '',
            embedding_profile_id:
                sessionConfig.config_selection.embedding_profile_id ||
                configDefaults?.default_embedding_profile_id ||
                '',
            prompt_profile_id: promptProfileId || undefined,
        }
    }

    const resolveSessionSnapshot = async (modeValue) => {
        const queryConfig = buildQueryConfigForMode(modeValue)
        setConfigResolving(true)
        try {
            const resolved = await experimentApi.resolveConfigSelection('chat', {
                ...queryConfig,
                mode: modeValue,
            })
            updateActiveConversationSessionConfig(prev => ({
                ...prev,
                config_selection: {
                    ...prev.config_selection,
                    ...queryConfig,
                },
                resolved_snapshot: resolved.data,
            }))
            return {
                queryConfig,
                resolvedSnapshot: resolved.data,
            }
        } finally {
            setConfigResolving(false)
        }
    }

    const isEmbeddingCompatibleForMode = (modeValue) => {
        if (modeValue === 'llm') {
            return true
        }
        const compatibleProfiles = getCompatibleEmbeddingProfiles()
        if (!knowledgeProfile?.detected_embedding && !knowledgeProfile?.profile?.embedding) {
            return true
        }
        if (compatibleProfiles.length === 0) {
            return false
        }
        const sessionConfig = normalizeSessionConfig(activeConversation?.sessionConfig, storeGlobalUser.selectedDatabase, queryMode)
        return compatibleProfiles.some(
            profile => profile.embedding_profile_id === sessionConfig.config_selection.embedding_profile_id
        )
    }

    // Utility functions
    const saveToStorage = () => {
        localStorage.setItem(STORAGE_KEYS.CONVERSATIONS, JSON.stringify(conversations))
        localStorage.setItem(STORAGE_KEYS.ACTIVE_ID, activeConversationId)
    }

    const loadFromStorage = () => {
        try {
            const savedConversations = localStorage.getItem(STORAGE_KEYS.CONVERSATIONS) || JSON.stringify(defaultConversations)
            const savedActiveId = localStorage.getItem(STORAGE_KEYS.ACTIVE_ID)

            if (savedConversations) {
                const parsed = JSON.parse(savedConversations)
                setConversations(parsed)

                if (savedActiveId && parsed.find((c) => c.id === savedActiveId)) {
                    setActiveConversationId(savedActiveId)
                } else if (parsed.length > 0) {
                    setActiveConversationId(parsed[0].id)
                }
            } else {
                // Create default conversation
                const defaultConv = {
                    id: 'default',
                    title: 'Chat 1',
                    messages: [],
                    createdAt: new Date(),
                    sessionConfig: normalizeSessionConfig({}, storeGlobalUser.selectedDatabase, queryMode),
                }
                setConversations([defaultConv])
                setActiveConversationId('default')
            }
        } catch (error) {
            console.error('Failed to load from storage:', error)
        }
    }

    const createNewConversation = () => {
        const newConv = {
            id: Date.now().toString(),
            title: `Chat ${new Date().toLocaleTimeString()}`,
            messages: [],
            createdAt: new Date(),
            sessionConfig: normalizeSessionConfig({}, storeGlobalUser.selectedDatabase, queryMode),
        }
        setConversations(prev => [newConv, ...prev])
        setActiveConversationId(newConv.id)
    }

    const deleteConversation = (id) => {
        setConversations(prev => prev.filter(c => c.id !== id))
        if (activeConversationId === id) {
            const remaining = conversations.filter(c => c.id !== id)
            if (remaining.length > 0) {
                setActiveConversationId(remaining[0].id)
            } else {
                createNewConversation()
            }
        }
    }

    const clearAllChats = () => {
        setConversations([])
        createNewConversation()
    }

    const activeConversation = conversations.find(c => c.id === activeConversationId)
    const activeSessionConfig = normalizeSessionConfig(
        activeConversation?.sessionConfig,
        storeGlobalUser.selectedDatabase,
        queryMode
    )

    const addMessage = (content, role, extraData = null) => {
        const newMessage = {
            id: Date.now(),
            content,
            role,
            timestamp: new Date(),
            // 添加检索信息字段
            entities: extraData?.entities || [],
            hyperedges: extraData?.hyperedges || [],
            text_units: extraData?.text_units || [],
            // 新增对比模式字段
            isCompare: extraData?.isCompare || false,
            compareResults: extraData?.compareResults || null
        }

        setConversations(prev =>
            prev.map(conv =>
                conv.id === activeConversationId
                    ? { ...conv, messages: [...conv.messages, newMessage] }
                    : conv
            )
        )
    }

    const updateLastMessage = (content, extraData = null) => {
        setConversations(prev =>
            prev.map(conv =>
                conv.id === activeConversationId
                    ? {
                        ...conv,
                        messages: conv.messages.map((msg, index) =>
                            index === conv.messages.length - 1
                                ? {
                                    ...msg,
                                    content,
                                    // 如果有新的检索信息，更新它们
                                    entities: extraData?.entities || msg.entities || [],
                                    hyperedges: extraData?.hyperedges || msg.hyperedges || [],
                                    text_units: extraData?.text_units || msg.text_units || [],
                                    // 更新对比结果
                                    isCompare: extraData?.isCompare !== undefined ? extraData.isCompare : msg.isCompare,
                                    compareResults: extraData?.compareResults || msg.compareResults
                                }
                                : msg
                        )
                    }
                    : conv
            )
        )
    }

    // 单模式查询函数
    const querySingleMode = async (question, mode) => {
        const { queryConfig, resolvedSnapshot } = await resolveSessionSnapshot(mode)
        const response = await fetch(`${SERVER_URL}/hyperrag/query`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                question: question,
                mode: mode,
                top_k: 60,
                max_token_for_text_unit: 1600,
                max_token_for_entity_context: 300,
                max_token_for_relation_context: 1600,
                only_need_context: false,
                response_type: 'Multiple Paragraphs',
                database: storeGlobalUser.selectedDatabase,
                query_config: queryConfig,
                resolved_snapshot: resolvedSnapshot,
            }),
        })

        if (!response.ok) {
            throw new Error(`Network error: ${response.status}`)
        }

        return response.json()
    }

    const handleSubmit = async () => {
        if (!inputValue.trim() || isLoading) {
return
}

        const modesToCheck = isCompareMode ? [compareMode1, compareMode2] : [queryMode]
        if (modesToCheck.some(modeValue => !isEmbeddingCompatibleForMode(modeValue))) {
            setConfigError('当前 Embedding 配置与知识库不兼容，请切换为兼容配置后再查询。')
            return
        }

        const userMessage = inputValue.trim()
        setInputValue('')
        setIsLoading(true)

        // Add user message
        addMessage(userMessage, 'user')

        if (isCompareMode) {
            // 对比模式：同时查询两个模式
            addMessage('正在对比分析中...', 'compare', { isCompare: true })

            try {
                const [result1, result2] = await Promise.all([
                    querySingleMode(userMessage, compareMode1),
                    querySingleMode(userMessage, compareMode2)
                ])

                const modeNames = {
                    'hyper': 'Hyper-RAG',
                    'hyper-lite': 'Hyper-RAG-Lite',
                    'graph': 'Graph-RAG',
                    'naive': 'RAG',
                    'llm': 'LLM',
                }

                const compareResults = {
                    mode1: {
                        name: modeNames[compareMode1] || compareMode1,
                        mode: compareMode1,
                        response: result1.success ? (result1.response || 'No response content') : `Error: ${result1.message}`,
                        entities: result1.entities || [],
                        hyperedges: result1.hyperedges || [],
                        text_units: result1.text_units || [],
                        success: result1.success
                    },
                    mode2: {
                        name: modeNames[compareMode2] || compareMode2,
                        mode: compareMode2,
                        response: result2.success ? (result2.response || 'No response content') : `Error: ${result2.message}`,
                        entities: result2.entities || [],
                        hyperedges: result2.hyperedges || [],
                        text_units: result2.text_units || [],
                        success: result2.success
                    }
                }

                updateLastMessage('对比分析完成', {
                    isCompare: true,
                    compareResults: compareResults
                })

            } catch (error) {
                console.error('Error in compare mode:', error)
                updateLastMessage(`对比分析出错: ${error instanceof Error ? error.message : 'Unknown error'}`, {
                    isCompare: true
                })
            }
        } else {
            // 单模式查询（原有逻辑）
            addMessage('正在思考中...', queryMode)

            try {
                const data = await querySingleMode(userMessage, queryMode)

                if (data.success) {
                    const modeNames = {
                        'hyper': 'Hyper-RAG',
                        'hyper-lite': 'Hyper-RAG-Lite',
                        'graph': 'Graph-RAG',
                        'naive': 'RAG',
                        'llm': 'LLM',
                    }
                    const modeName = modeNames[queryMode] || queryMode

                    let responseContent = data.response || 'No response content'
                    responseContent += `\n\n---\n*Mode: ${modeName}*`

                    updateLastMessage(responseContent, {
                        entities: data.entities || [],
                        hyperedges: data.hyperedges || [],
                        text_units: data.text_units || []
                    })
                } else {
                    throw new Error(data.message || 'Query failed')
                }
            } catch (error) {
                console.error('Error sending message:', error)
                updateLastMessage(`Sorry, an error occurred: ${error instanceof Error ? error.message : 'Unknown error'}`)
            }
        }

        setIsLoading(false)
    }

    const handleKeyPress = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            handleSubmit()
        }
    }

    // Effects
    useEffect(() => {
        storeGlobalUser.restoreSelectedDatabase()
        storeGlobalUser.loadDatabases()
        loadFromStorage()
        loadModeSettings()
        loadConfigAssets()

        // 添加storage事件监听器
        window.addEventListener('storage', handleStorageChange)

        return () => {
            window.removeEventListener('storage', handleStorageChange)
        }
    }, [])

    useEffect(() => {
        if (conversations.length > 0) {
            saveToStorage()
        }
    }, [conversations, activeConversationId])

    // 当availableModes变化时，确保当前选择的mode在可用列表中
    useEffect(() => {
        if (availableModes.length > 0 && !availableModes.includes(queryMode)) {
            setQueryMode(availableModes[0])
        }
    }, [availableModes, queryMode])

    // 当对比模式切换时，确保选择的模式在可用列表中
    useEffect(() => {
        if (availableModes.length > 0) {
            if (!availableModes.includes(compareMode1)) {
                setCompareMode1(availableModes[0])
            }
            if (!availableModes.includes(compareMode2)) {
                setCompareMode2(availableModes[Math.min(1, availableModes.length - 1)])
            }
        }
    }, [availableModes, compareMode1, compareMode2])

    useEffect(() => {
        if (!configDefaults || conversations.length === 0) {
            return
        }
        setConversations(prev =>
            prev.map(conv =>
                conv.sessionConfig
                    ? conv
                    : {
                        ...conv,
                        sessionConfig: normalizeSessionConfig({}, storeGlobalUser.selectedDatabase, queryMode),
                    }
            )
        )
    }, [configDefaults])

    useEffect(() => {
        if (!activeConversation?.sessionConfig) {
            return
        }
        const sessionConfig = normalizeSessionConfig(activeConversation.sessionConfig)
        if (sessionConfig.query_mode && sessionConfig.query_mode !== queryMode) {
            setQueryMode(sessionConfig.query_mode)
        }
        if (sessionConfig.database && sessionConfig.database !== storeGlobalUser.selectedDatabase) {
            storeGlobalUser.setSelectedDatabase(sessionConfig.database)
        }
    }, [activeConversationId, configDefaults])

    useEffect(() => {
        loadKnowledgeProfile(storeGlobalUser.selectedDatabase)
        if (!activeConversationId || !storeGlobalUser.selectedDatabase) {
            return
        }
        updateActiveConversationSessionConfig(prev => {
            if (prev.database === storeGlobalUser.selectedDatabase) {
                return prev
            }
            return {
                ...prev,
                database: storeGlobalUser.selectedDatabase,
            }
        })
    }, [storeGlobalUser.selectedDatabase, activeConversationId])

    useEffect(() => {
        if (!activeConversationId || !configDefaults) {
            return
        }
        updateActiveConversationSessionConfig(prev => {
            const selectedPrompt = promptProfiles.find(
                profile => profile.prompt_profile_id === prev.config_selection.prompt_profile_id
            )
            const nextPromptProfileId =
                !selectedPrompt || selectedPrompt.target_family !== getPromptFamilyForMode(queryMode)
                    ? getDefaultPromptProfileId(queryMode)
                    : prev.config_selection.prompt_profile_id

            if (
                prev.query_mode === queryMode &&
                prev.config_selection.prompt_profile_id === nextPromptProfileId
            ) {
                return prev
            }
            return {
                ...prev,
                query_mode: queryMode,
                config_selection: {
                    ...prev.config_selection,
                    prompt_profile_id: nextPromptProfileId,
                },
            }
        })
    }, [queryMode, activeConversationId, configDefaults, promptProfiles])

    useEffect(() => {
        const detectedEmbedding = knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding
        if (!activeConversationId || !detectedEmbedding) {
            return
        }
        const compatibleProfiles = getCompatibleEmbeddingProfiles()
        if (compatibleProfiles.length === 0) {
            return
        }
        if (
            compatibleProfiles.some(
                profile => profile.embedding_profile_id === activeSessionConfig.config_selection.embedding_profile_id
            )
        ) {
            return
        }
        updateActiveConversationSessionConfig(prev => ({
            ...prev,
            config_selection: {
                ...prev.config_selection,
                embedding_profile_id: compatibleProfiles[0].embedding_profile_id,
            },
        }))
    }, [knowledgeProfile, embeddingProfiles, activeConversationId, activeSessionConfig.config_selection.embedding_profile_id])

    useEffect(() => {
        if (!activeConversationId || !configDefaults) {
            return
        }
        let cancelled = false
        resolveSessionSnapshot(queryMode)
            .then(() => {
                if (!cancelled) {
                    setConfigError('')
                }
            })
            .catch((error) => {
                if (!cancelled) {
                    setConfigError(error instanceof Error ? error.message : '配置快照解析失败')
                }
            })
        return () => {
            cancelled = true
        }
    }, [
        activeConversationId,
        activeSessionConfig.config_selection.llm_profile_id,
        activeSessionConfig.config_selection.embedding_profile_id,
        activeSessionConfig.config_selection.prompt_profile_id,
        queryMode,
        configDefaults,
    ])

    return (
        <div className="flex bg-gray-50">
            {/* Sidebar */}
            <div className="w-52 bg-gray-100 border-r border-gray-200 flex flex-col">

                {/* Mode Selector */}
                <div className="flex items-center space-x-1 p-3 text-base">
                    <div className="flex flex-col bg-gray-100 rounded-lg p-1 w-full space-y-1">
                        <div className="flex items-center space-x-2 mb-3">
                            <Settings className="w-5 h-5 shrink-0 text-gray-500" />
                            <span className="font-medium text-gray-700 flex-1">Mode: </span>
                            {/* 对比模式开关 */}
                            <div className=" p-2 bg-white rounded-md">
                                <label className="flex items-center cursor-pointer">
                                    <input
                                        type="checkbox"
                                        checked={isCompareMode}
                                        onChange={(e) => setIsCompareMode(e.target.checked)}
                                        className="rounded"
                                    />
                                    <span className="text-sm font-medium text-gray-700 ml-1">对比</span>
                                    <GitCompare className="w-4 h-4 text-blue-500" />
                                </label>
                            </div>
                        </div>


                        {isCompareMode ? (
                            /* 对比模式：显示两个模式选择器 */
                            <div className="space-y-3">
                                <div>
                                    <span className="text-xs text-gray-500 mb-1 block">Mode 1:</span>
                                    <div className="space-y-1">
                                        {enabledModes.map((mode) => {
                                            const IconComponent = mode.icon
                                            return (
                                                <button
                                                    key={`mode1-${mode.value}`}
                                                    onClick={() => setCompareMode1(mode.value)}
                                                    className={`text-base flex items-center space-x-2 px-3 py-1.5 rounded-md font-medium transition-all duration-200 cursor-pointer w-full ${compareMode1 === mode.value
                                                        ? `${mode.color} text-white shadow-md`
                                                        : 'text-gray-600 hover:bg-gray-200'
                                                        }`}
                                                >
                                                    <IconComponent className="w-3 h-3 shrink-0" />
                                                    <span>{mode.label}</span>
                                                </button>
                                            )
                                        })}
                                    </div>
                                </div>
                                <div>
                                    <span className="text-xs text-gray-500 mb-1 block">Mode 2:</span>
                                    <div className="space-y-1">
                                        {enabledModes.map((mode) => {
                                            const IconComponent = mode.icon
                                            return (
                                                <button
                                                    key={`mode2-${mode.value}`}
                                                    onClick={() => setCompareMode2(mode.value)}
                                                    className={`text-base flex items-center space-x-2 px-3 py-1.5 rounded-md font-medium transition-all duration-200 cursor-pointer w-full ${compareMode2 === mode.value
                                                        ? `${mode.color} text-white shadow-md`
                                                        : 'text-gray-600 hover:bg-gray-200'
                                                        }`}
                                                >
                                                    <IconComponent className="w-3 h-3 shrink-0" />
                                                    <span>{mode.label}</span>
                                                </button>
                                            )
                                        })}
                                    </div>
                                </div>
                            </div>
                        ) : (
                            /* 单模式：显示原有的模式选择器 */
                            enabledModes.map((mode) => {
                                const IconComponent = mode.icon
                                return (
                                    <button
                                        key={mode.value}
                                        onClick={() => setQueryMode(mode.value)}
                                        className={`text-base flex items-center space-x-2 px-4 py-2 rounded-md font-medium transition-all duration-200 cursor-pointer ${queryMode === mode.value
                                            ? `${mode.color} text-white shadow-md`
                                            : 'text-gray-600 hover:bg-gray-200'
                                            }`}
                                    >
                                        <IconComponent className="w-4 h-4 shrink-0" />
                                        <span>{mode.label}</span>
                                    </button>
                                )
                            })
                        )}
                    </div>
                </div>

                {/* Header */}
                <Separator className="my-3" />
                <div className="p-4 border-b border-gray-200">
                    <Button
                        onClick={createNewConversation}
                        className="w-full"
                        variant="outline"
                    >
                        <Plus className="w-4 h-4 mr-2" />
                        New Conversation
                    </Button>
                </div>

                {/* Conversations List */}
                <ScrollArea className="flex-1 p-2">
                    <div className="space-y-2">
                        {conversations.map((conv) => (
                            <div
                                key={conv.id}
                                className={`group p-1 rounded-lg cursor-pointer transition-colors ${activeConversationId === conv.id
                                    ? 'bg-blue-50 border border-blue-200'
                                    : 'hover:bg-gray-50'
                                    }`}
                                onClick={() => setActiveConversationId(conv.id)}
                            >
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center space-x-2 flex-1 min-w-0">
                                        <MessageCircle className="w-4 h-4 text-gray-500" />
                                        <span className="text-sm font-medium text-gray-900 truncate">
                                            {conv.title}
                                        </span>
                                    </div>
                                    <Button
                                        variant="ghost"
                                        size="icon"
                                        className="opacity-0 group-hover:opacity-100 h-6 w-6"
                                        onClick={(e) => {
                                            e.stopPropagation()
                                            deleteConversation(conv.id)
                                        }}
                                    >
                                        <Trash2 className="w-3 h-3" />
                                    </Button>
                                </div>

                            </div>
                        ))}
                    </div>
                </ScrollArea>

                {/* Controls */}
                <div className="p-4 border-t border-gray-200 space-y-4">
                    <Button
                        variant="outline"
                        onClick={clearAllChats}
                        className="w-full"
                    >
                        <RotateCcw className="w-4 h-4 mr-2" />
                        Clear All Chats
                    </Button>
                </div>

            </div>

            {/* Main Content */}
            <div className="flex-1 flex flex-col">
                {/* Top Bar */}
                <div className="bg-white border-b border-gray-200 p-4">
                    <div className="flex items-center justify-between gap-4 w-full">
                        <div className="flex items-center space-x-4 flex-wrap">
                            <Database className="w-5 h-5 text-gray-500" />
                            <span className="font-medium text-gray-700">Database:</span>
                            <DatabaseSelector
                                mode="buttons"
                                showCurrent={true}
                                showRefresh={true}
                                placeholder=""
                                style={{}}
                                size="small"
                                disabled={false}
                            />
                        </div>
                        <button
                            type="button"
                            onClick={() => setConfigPanelOpen(prev => !prev)}
                            className="inline-flex items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
                        >
                            <Settings className="h-4 w-4" />
                            <span>会话配置</span>
                            {configPanelOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                    </div>

                    {configPanelOpen && (
                        <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50 p-4">
                            <div className="grid gap-4 md:grid-cols-3">
                                <div className="space-y-2">
                                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">LLM</div>
                                    <select
                                        value={activeSessionConfig.config_selection.llm_profile_id || ''}
                                        disabled={configLoading}
                                        onChange={(e) =>
                                            updateActiveConversationSessionConfig(prev => ({
                                                ...prev,
                                                config_selection: {
                                                    ...prev.config_selection,
                                                    llm_profile_id: e.target.value,
                                                },
                                            }))
                                        }
                                        className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                                    >
                                        {llmProfiles.map(profile => (
                                            <option key={profile.llm_profile_id} value={profile.llm_profile_id}>
                                                {profile.name}
                                            </option>
                                        ))}
                                    </select>
                                </div>

                                <div className="space-y-2">
                                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">Embedding</div>
                                    <select
                                        value={activeSessionConfig.config_selection.embedding_profile_id || ''}
                                        disabled={configLoading}
                                        onChange={(e) =>
                                            updateActiveConversationSessionConfig(prev => ({
                                                ...prev,
                                                config_selection: {
                                                    ...prev.config_selection,
                                                    embedding_profile_id: e.target.value,
                                                },
                                            }))
                                        }
                                        className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                                    >
                                        {(getCompatibleEmbeddingProfiles().length > 0 ||
                                        !(knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding)
                                            ? getCompatibleEmbeddingProfiles()
                                            : embeddingProfiles
                                        ).map(profile => (
                                            <option
                                                key={profile.embedding_profile_id}
                                                value={profile.embedding_profile_id}
                                            >
                                                {profile.name}
                                            </option>
                                        ))}
                                    </select>
                                </div>

                                <div className="space-y-2">
                                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                                        Prompt
                                    </div>
                                    <select
                                        value={activeSessionConfig.config_selection.prompt_profile_id || ''}
                                        disabled={configLoading}
                                        onChange={(e) =>
                                            updateActiveConversationSessionConfig(prev => ({
                                                ...prev,
                                                config_selection: {
                                                    ...prev.config_selection,
                                                    prompt_profile_id: e.target.value,
                                                },
                                            }))
                                        }
                                        className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                                    >
                                        {getPromptOptionsForMode(queryMode).map(profile => (
                                            <option key={profile.prompt_profile_id} value={profile.prompt_profile_id}>
                                                {profile.name}
                                            </option>
                                        ))}
                                    </select>
                                </div>
                            </div>

                            <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-gray-600">
                                <button
                                    type="button"
                                    onClick={() => {
                                        window.location.hash = '#/Experiments/config-center'
                                    }}
                                    className="rounded-full bg-blue-50 px-3 py-1 font-medium text-blue-700 transition hover:bg-blue-100"
                                >
                                    打开配置中心
                                </button>
                                <span
                                    className={`rounded-full px-3 py-1 font-medium ${
                                        isEmbeddingCompatibleForMode(queryMode)
                                            ? 'bg-emerald-100 text-emerald-700'
                                            : 'bg-red-100 text-red-700'
                                    }`}
                                >
                                    兼容状态: {queryMode === 'llm' ? 'LLM 模式无需检索' : isEmbeddingCompatibleForMode(queryMode) ? '已匹配' : '不兼容'}
                                </span>
                                <span className="rounded-full bg-white px-3 py-1">
                                    知识库画像: {knowledgeProfile?.status || 'unknown'}
                                </span>
                                <span className="rounded-full bg-white px-3 py-1">
                                    模式: {getModeLabel(queryMode)}
                                </span>
                                {configResolving && (
                                    <span className="rounded-full bg-blue-100 px-3 py-1 text-blue-700">
                                        解析快照中...
                                    </span>
                                )}
                            </div>

                            {(knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding) && (
                                <div className="mt-3 rounded-lg bg-white px-3 py-2 text-sm text-gray-600">
                                    当前数据库构建 Embedding:
                                    {' '}
                                    {(() => {
                                        const embedding = knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding
                                        const name = embedding?.model_name || '未知模型'
                                        const dim = embedding?.embedding_dim ? ` / ${embedding.embedding_dim}维` : ''
                                        return `${name}${dim}`
                                    })()}
                                </div>
                            )}

                            {configError && (
                                <div className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                                    <span>{configError}</span>
                                </div>
                            )}

                            {activeSessionConfig.resolved_snapshot && (
                                <div className="mt-3 grid gap-3 md:grid-cols-3">
                                    <div className="rounded-lg bg-white p-3">
                                        <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                                            实际 LLM
                                        </div>
                                        <div className="mt-1 text-sm text-gray-800">
                                            {activeSessionConfig.resolved_snapshot?.llm?.model_name || '未解析'}
                                        </div>
                                    </div>
                                    <div className="rounded-lg bg-white p-3">
                                        <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                                            实际 Embedding
                                        </div>
                                        <div className="mt-1 text-sm text-gray-800">
                                            {activeSessionConfig.resolved_snapshot?.embedding?.model_name || '未解析'}
                                            {activeSessionConfig.resolved_snapshot?.embedding?.embedding_dim
                                                ? ` / ${activeSessionConfig.resolved_snapshot.embedding.embedding_dim}维`
                                                : ''}
                                        </div>
                                    </div>
                                    <div className="rounded-lg bg-white p-3">
                                        <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                                            Prompt 来源
                                        </div>
                                        <div className="mt-1 text-sm text-gray-800">
                                            {activeSessionConfig.resolved_snapshot?.source_assets?.prompt_profile?.name ||
                                                '默认/未绑定'}
                                        </div>
                                    </div>
                                </div>
                            )}
                        </div>
                                    )}
                                </div>

                                {/* Chat Area */}
                <div className="flex-1 flex flex-col">
                    {/* Messages */}
                    <ScrollArea className="p-4 pb-0 h-[calc(100vh-210px)] bg-white">
                        {activeConversation?.messages.length === 0 ? (
                            <div className="flex-1 flex items-center justify-center mt-20">
                                <div className="text-center">
                                    <Bot className="w-16 h-16 text-gray-400 mx-auto mb-4" />
                                    <h3 className="text-lg font-medium text-gray-900 mb-2">
                                        Welcome to Hyper-RAG
                                    </h3>
                                    <p className="text-gray-500 max-w-md">
                                        Ask me anything about your knowledge base. I&apos;ll help you find the
                                        information you need using advanced RAG technology.
                                    </p>
                                </div>
                            </div>
                        ) : (
                            <div className="space-y-6 mx-auto">
                                {activeConversation?.messages.map((message) => (
                                    <div key={message.id + message.content} className="flex space-x-4">
                                        <Avatar>
                                            {message.role === 'user' ? (
                                                <AvatarFallback>
                                                    <User className="w-5 h-5" />
                                                </AvatarFallback>
                                            ) : (
                                                <AvatarFallback>
                                                    {message.isCompare ? (
                                                        <GitCompare className="w-5 h-5" />
                                                    ) : (
                                                        <Bot className="w-5 h-5" />
                                                    )}
                                                </AvatarFallback>
                                            )}
                                        </Avatar>

                                        <div className="flex-1 space-y-2">
                                            <div className="flex items-center space-x-2">
                                                <span className="font-medium text-gray-900">
                                                    {message.isCompare ? '对比分析' : getModeLabel(message.role)}
                                                </span>
                                                <span className="text-xs text-gray-500">
                                                    {new Date(message.timestamp).toLocaleTimeString()}
                                                </span>
                                            </div>

                                            {message.isCompare && message.compareResults ? (
                                                /* 对比模式的消息展示 */
                                                <div className="grid grid-cols-2 gap-4">
                                                    {/* 模式1结果 */}
                                                    <div className="flex flex-col bg-blue-50 border border-blue-200 rounded-lg p-4">
                                                        <div className="flex items-center space-x-2 mb-3">
                                                            <div className="flex items-center space-x-2">
                                                                {(() => {
                                                                    const mode = allModes.find(m => m.value === message.compareResults.mode1.mode)
                                                                    const IconComponent = mode?.icon || Bot
                                                                    return <IconComponent className="w-4 h-4" />
                                                                })()}
                                                                <span className="font-medium text-blue-800">
                                                                    {message.compareResults.mode1.name}
                                                                </span>
                                                            </div>
                                                            {!message.compareResults.mode1.success && (
                                                                <span className="text-xs text-red-500">Failed</span>
                                                            )}
                                                        </div>

                                                        <div className="flex-1 flex flex-col">
                                                            <div className="flex-1 prose prose-sm">
                                                                <ReactMarkdown
                                                                    components={{
                                                                        p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                                                                        code: ({ children, className }) => (
                                                                            <code className={`${className} bg-blue-100 px-1 rounded`}>
                                                                                {children}
                                                                            </code>
                                                                        ),
                                                                        pre: ({ children }) => (
                                                                            <pre className="bg-blue-100 p-3 rounded-md overflow-x-auto">
                                                                                {children}
                                                                            </pre>
                                                                        ),
                                                                    }}
                                                                >
                                                                    {message.compareResults.mode1.response}
                                                                </ReactMarkdown>
                                                            </div>

                                                            {message.compareResults.mode1.success && (
                                                                <div className='overflow-auto pl-2'>
                                                                    <RetrievalInfo
                                                                        entities={message.compareResults.mode1.entities || []}
                                                                        hyperedges={message.compareResults.mode1.hyperedges || []}
                                                                        textUnits={message.compareResults.mode1.text_units || []}
                                                                        mode={message.compareResults.mode1.mode}
                                                                    />

                                                                    {((message.compareResults.mode1.entities && message.compareResults.mode1.entities.length > 0) ||
                                                                        (message.compareResults.mode1.hyperedges && message.compareResults.mode1.hyperedges.length > 0)) && (
                                                                            <div className="mt-4">
                                                                                <RetrievalHyperGraph
                                                                                    entities={message.compareResults.mode1.entities || []}
                                                                                    hyperedges={message.compareResults.mode1.hyperedges || []}
                                                                                    height="300px"
                                                                                    mode={message.compareResults.mode1.mode}
                                                                                    graphId={`compare-graph-1-${message.id}`}
                                                                                />
                                                                            </div>
                                                                        )}
                                                                </div>
                                                            )}
                                                        </div>
                                                    </div>

                                                    {/* 模式2结果 */}
                                                    <div className="flex flex-col bg-green-50 border border-green-200 rounded-lg p-4">
                                                        <div className="flex items-center space-x-2 mb-3">
                                                            <div className="flex items-center space-x-2">
                                                                {(() => {
                                                                    const mode = allModes.find(m => m.value === message.compareResults.mode2.mode)
                                                                    const IconComponent = mode?.icon || Bot
                                                                    return <IconComponent className="w-4 h-4" />
                                                                })()}
                                                                <span className="font-medium text-green-800">
                                                                    {message.compareResults.mode2.name}
                                                                </span>
                                                            </div>
                                                            {!message.compareResults.mode2.success && (
                                                                <span className="text-xs text-red-500">Failed</span>
                                                            )}
                                                        </div>

                                                        <div className="flex-1 flex flex-col">
                                                            <div className="flex-1 prose prose-sm">
                                                                <ReactMarkdown
                                                                    components={{
                                                                        p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                                                                        code: ({ children, className }) => (
                                                                            <code className={`${className} bg-green-100 px-1 rounded`}>
                                                                                {children}
                                                                            </code>
                                                                        ),
                                                                        pre: ({ children }) => (
                                                                            <pre className="bg-green-100 p-3 rounded-md overflow-x-auto">
                                                                                {children}
                                                                            </pre>
                                                                        ),
                                                                    }}
                                                                >
                                                                    {message.compareResults.mode2.response}
                                                                </ReactMarkdown>
                                                            </div>

                                                            {message.compareResults.mode2.success && (
                                                                <div className='overflow-auto pl-2'>
                                                                    <RetrievalInfo
                                                                        entities={message.compareResults.mode2.entities || []}
                                                                        hyperedges={message.compareResults.mode2.hyperedges || []}
                                                                        textUnits={message.compareResults.mode2.text_units || []}
                                                                        mode={message.compareResults.mode2.mode}
                                                                    />

                                                                    {((message.compareResults.mode2.entities && message.compareResults.mode2.entities.length > 0) ||
                                                                        (message.compareResults.mode2.hyperedges && message.compareResults.mode2.hyperedges.length > 0)) && (
                                                                            <div className="mt-4">
                                                                                <RetrievalHyperGraph
                                                                                    entities={message.compareResults.mode2.entities || []}
                                                                                    hyperedges={message.compareResults.mode2.hyperedges || []}
                                                                                    height="300px"
                                                                                    mode={message.compareResults.mode2.mode}
                                                                                    graphId={`compare-graph-2-${message.id}`}
                                                                                />
                                                                            </div>
                                                                        )}
                                                                </div>
                                                            )}
                                                        </div>
                                                    </div>
                                                </div>
                                            ) : (
                                                /* 单模式的消息展示（原有逻辑） */
                                                <div className={`rounded-lg p-4 ${message.role === 'user'
                                                    ? 'bg-blue-50 border border-blue-200'
                                                    : 'bg-gray-50 border border-gray-200'
                                                    }`}>
                                                    {message.role !== 'user' ? (
                                                        <div className='flex'>
                                                            <div className="flex-1 prose prose-sm z-0">
                                                                <ReactMarkdown
                                                                    components={{
                                                                        p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                                                                        code: ({ children, className }) => (
                                                                            <code className={`${className} bg-gray-100 px-1 rounded`}>
                                                                                {children}
                                                                            </code>
                                                                        ),
                                                                        pre: ({ children }) => (
                                                                            <pre className="bg-gray-100 p-3 rounded-md overflow-x-auto">
                                                                                {children}
                                                                            </pre>
                                                                        ),
                                                                    }}
                                                                >
                                                                    {message.content}
                                                                </ReactMarkdown>
                                                            </div>
                                                            <div className='flex-[0.7] overflow-auto pl-2 z-10'>
                                                                {/* 显示检索信息 */}
                                                                <RetrievalInfo
                                                                    entities={message.entities || []}
                                                                    hyperedges={message.hyperedges || []}
                                                                    textUnits={message.text_units || []}
                                                                    mode={message.role}
                                                                />

                                                                {/* 超图可视化展示 */}
                                                                {((message.entities && message.entities.length > 0) ||
                                                                    (message.hyperedges && message.hyperedges.length > 0)) && (
                                                                        <div className="mt-4">
                                                                            <RetrievalHyperGraph
                                                                                entities={message.entities || []}
                                                                                hyperedges={message.hyperedges || []}
                                                                                height="400px"
                                                                                mode={message.role}
                                                                                graphId={`retrieval-graph-${message.id}`}
                                                                            />
                                                                        </div>
                                                                    )}
                                                            </div>
                                                        </div>
                                                    ) : (
                                                        <p className="text-gray-900 whitespace-pre-wrap m-0">
                                                            {message.content}
                                                        </p>
                                                    )}
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </ScrollArea>

                    {/* Input Area */}
                    <div className="border-t border-gray-200 bg-white p-2">
                        <div className="max-w-4xl mx-auto">
                            <div className="flex space-x-4 items-center">
                                <Textarea
                                    value={inputValue}
                                    onChange={(e) => setInputValue(e.target.value)}
                                    onKeyPress={handleKeyPress}
                                    placeholder={isCompareMode
                                        ? `对比 ${getModeLabel(compareMode1)} 和 ${getModeLabel(compareMode2)} 的回答...`
                                        : "Ask me anything about your knowledge base..."
                                    }
                                    className="flex-1 h-7 resize-none"
                                    disabled={isLoading || configResolving}
                                />
                                <Button
                                    onClick={handleSubmit}
                                    disabled={
                                        !inputValue.trim() ||
                                        isLoading ||
                                        configResolving ||
                                        (isCompareMode
                                            ? !isEmbeddingCompatibleForMode(compareMode1) ||
                                              !isEmbeddingCompatibleForMode(compareMode2)
                                            : !isEmbeddingCompatibleForMode(queryMode))
                                    }
                                    size="lg"
                                    className="px-6"
                                >
                                    {isLoading ? (
                                        <Loader2 className="w-4 h-4 animate-spin" />
                                    ) : (
                                        <Send className="w-4 h-4" />
                                    )}
                                </Button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    )
}

export default observer(HyperRAGHome)
