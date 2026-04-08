import React, { useState, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

// 服务器URL配置
import { SERVER_URL } from '../../../utils/index'
import { experimentApi } from '../../Experiments/api'

const DocumentManager = () => {
  const { t } = useTranslation();
  const [files, setFiles] = useState([]);
  const [selectedFiles, setSelectedFiles] = useState(new Set());
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isEmbedding, setIsEmbedding] = useState(false);
  const [uploadProgress, setUploadProgress] = useState({});
  const [embeddingProgress, setEmbeddingProgress] = useState({});
  const [notification, setNotification] = useState(null);
  const [progressDetails, setProgressDetails] = useState({});
  const [logs, setLogs] = useState([]);
  const [showLogs, setShowLogs] = useState(false);
  const [chunkSize, setChunkSize] = useState(1000);
  const [chunkOverlap, setChunkOverlap] = useState(200);
  const [llmProfiles, setLlmProfiles] = useState([]);
  const [embeddingProfiles, setEmbeddingProfiles] = useState([]);
  const [promptProfiles, setPromptProfiles] = useState([]);
  const [configDefaults, setConfigDefaults] = useState(null);
  const [configSelection, setConfigSelection] = useState({
    llm_profile_id: '',
    embedding_profile_id: '',
    prompt_profile_id: '',
  });
  const [resolvedSnapshot, setResolvedSnapshot] = useState(null);
  const [knowledgeProfiles, setKnowledgeProfiles] = useState({});
  const [configLoading, setConfigLoading] = useState(false);
  const [configResolving, setConfigResolving] = useState(false);
  const [configError, setConfigError] = useState('');
  const fileInputRef = useRef(null);
  const wsRef = useRef(null);
  const logsEndRef = useRef(null);

  // 获取已上传的文件列表
  useEffect(() => {
    fetchFiles();
    connectWebSocket();
    loadConfigAssets();

    // 清理函数
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  // 建立WebSocket连接
  const connectWebSocket = () => {
    try {
      const wsUrl = SERVER_URL.replace('http', 'ws') + '/ws';
      wsRef.current = new WebSocket(wsUrl);

      wsRef.current.onopen = () => {
        console.log('WebSocket连接已建立');
      };

      wsRef.current.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          handleProgressUpdate(data);
        } catch (error) {
          console.error('解析WebSocket消息失败:', error);
        }
      };

      wsRef.current.onclose = () => {
        console.log('WebSocket连接已关闭');
        // 3秒后尝试重连
        setTimeout(connectWebSocket, 3000);
      };

      wsRef.current.onerror = (error) => {
        console.error('WebSocket错误:', error);
      };
    } catch (error) {
      console.error('WebSocket连接失败:', error);
    }
  };

  // 处理进度更新
  const handleProgressUpdate = (data) => {
    switch (data.type) {
      case 'progress':
        setEmbeddingProgress(prev => ({
          ...prev,
          current: data.current,
          total: data.total,
          percentage: data.percentage,
          message: data.message
        }));
        break;

      case 'file_processing':
        setProgressDetails(prev => ({
          ...prev,
          [data.file_id]: {
            filename: data.filename,
            stage: data.stage,
            message: data.message
          }
        }));
        break;

      case 'file_completed':
        setProgressDetails(prev => {
          const updated = { ...prev };
          delete updated[data.file_id];
          return updated;
        });
        // 更新文件列表中的状态
        setFiles(prev => prev.map(file =>
          file.file_id === data.file_id
            ? { ...file, status: 'embedded' }
            : file
        ));
        break;

      case 'file_error':
        setProgressDetails(prev => ({
          ...prev,
          [data.file_id]: {
            error: data.error,
            message: `错误: ${data.error}`
          }
        }));
        // 更新文件列表中的状态
        setFiles(prev => prev.map(file =>
          file.file_id === data.file_id
            ? { ...file, status: 'error' }
            : file
        ));
        break;

      case 'all_completed':
        setIsEmbedding(false);
        setEmbeddingProgress({});
        setProgressDetails({});
        setSelectedFiles(new Set());
        showNotification(t('files.all_completed'), 'success');
        fetchFiles(); // 刷新文件列表
        break;

      case 'error':
        setIsEmbedding(false);
        setEmbeddingProgress({});
        setProgressDetails({});
        showNotification(data.error, 'error');
        break;

      case 'log': {
        // 处理日志消息
        const logEntry = {
          id: Date.now() + Math.random(),
          timestamp: new Date(data.timestamp * 1000).toLocaleTimeString(),
          level: data.level,
          message: data.message
        };
        setLogs(prev => [...prev.slice(-49), logEntry]); // 保留最近50条日志
        // 自动滚动到底部
        setTimeout(() => {
          logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
        }, 100);
        break;
      }

      default:
        break;
    }
  };

  const getDefaultPromptProfileId = (defaultsValue = configDefaults) => {
    const bindings = defaultsValue?.default_prompt_bindings || {};
    return bindings.hyperrag_insert || bindings['04_knowledge_build'] || '';
  };

  const loadConfigAssets = async () => {
    setConfigLoading(true);
    try {
      const [llms, embeddings, prompts, defaultsData] = await Promise.all([
        experimentApi.getLLMProfiles(),
        experimentApi.getEmbeddingProfiles(),
        experimentApi.getPromptProfiles(),
        experimentApi.getConfigDefaults(),
      ]);
      setLlmProfiles(llms);
      setEmbeddingProfiles(embeddings);
      setPromptProfiles(prompts.filter(item => item.target_family === 'hyperrag_insert'));
      setConfigDefaults(defaultsData);
      setConfigSelection(prev => ({
        llm_profile_id: prev.llm_profile_id || defaultsData?.default_llm_profile_id || '',
        embedding_profile_id:
          prev.embedding_profile_id || defaultsData?.default_embedding_profile_id || '',
        prompt_profile_id: prev.prompt_profile_id || getDefaultPromptProfileId(defaultsData),
      }));
      setConfigError('');
    } catch (error) {
      console.error('加载配置中心失败:', error);
      setConfigError(error instanceof Error ? error.message : '配置中心加载失败');
    } finally {
      setConfigLoading(false);
    }
  };

  const getSelectedDatabaseNames = () => {
    const names = new Set(
      files
        .filter(file => selectedFiles.has(file.file_id))
        .map(file => file.database_name)
        .filter(Boolean)
    );
    return Array.from(names);
  };

  const loadKnowledgeProfilesForSelection = async (databaseNames) => {
    if (!databaseNames.length) {
      setKnowledgeProfiles({});
      return;
    }
    try {
      const entries = await Promise.all(
        databaseNames.map(async (databaseName) => [
          databaseName,
          await experimentApi.getDatabaseKnowledgeProfile(databaseName),
        ])
      );
      setKnowledgeProfiles(Object.fromEntries(entries));
    } catch (error) {
      console.error('加载知识库画像失败:', error);
      setKnowledgeProfiles({});
    }
  };

  const isEmbeddingProfileCompatibleWithKnowledge = (profile, knowledgeProfile) => {
    const detectedEmbedding = knowledgeProfile?.profile?.embedding || knowledgeProfile?.detected_embedding;
    if (!detectedEmbedding) {
      return true;
    }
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
      );
    }
    return profile.embedding_dim === detectedEmbedding.embedding_dim;
  };

  const getCompatibleEmbeddingProfiles = () => {
    const databaseNames = getSelectedDatabaseNames();
    if (databaseNames.length === 0) {
      return embeddingProfiles;
    }
    return embeddingProfiles.filter(profile =>
      databaseNames.every(databaseName =>
        isEmbeddingProfileCompatibleWithKnowledge(profile, knowledgeProfiles[databaseName])
      )
    );
  };

  const isCurrentEmbeddingCompatible = () => {
    if (selectedFiles.size === 0) {
      return true;
    }
    const selectedProfile = embeddingProfiles.find(
      profile => profile.embedding_profile_id === configSelection.embedding_profile_id
    );
    if (!selectedProfile) {
      return false;
    }
    return getSelectedDatabaseNames().every(databaseName =>
      isEmbeddingProfileCompatibleWithKnowledge(selectedProfile, knowledgeProfiles[databaseName])
    );
  };

  const resolveEmbedSnapshot = async (selection = configSelection) => {
    setConfigResolving(true);
    try {
      const resolved = await experimentApi.resolveConfigSelection('file_embed', selection);
      setResolvedSnapshot(resolved.data);
      setConfigError('');
      return resolved.data;
    } catch (error) {
      console.error('解析嵌入快照失败:', error);
      setConfigError(error instanceof Error ? error.message : '嵌入快照解析失败');
      setResolvedSnapshot(null);
      throw error;
    } finally {
      setConfigResolving(false);
    }
  };

  const fetchFiles = async () => {
    try {
      const response = await fetch(`${SERVER_URL}/files`);
      const data = await response.json();
      setFiles(data.files || []);
    } catch (error) {
      showNotification(t('files.fetch_files_failed'), 'error');
    }
  };

  const showNotification = (message, type = 'info') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3000);
  };

  useEffect(() => {
    loadKnowledgeProfilesForSelection(getSelectedDatabaseNames());
  }, [selectedFiles, files]);

  useEffect(() => {
    if (!configDefaults) {
      return;
    }
    const compatibleProfiles = getCompatibleEmbeddingProfiles();
    if (
      compatibleProfiles.length > 0 &&
      !compatibleProfiles.some(
        profile => profile.embedding_profile_id === configSelection.embedding_profile_id
      )
    ) {
      setConfigSelection(prev => ({
        ...prev,
        embedding_profile_id: compatibleProfiles[0].embedding_profile_id,
      }));
    }
  }, [knowledgeProfiles, embeddingProfiles, configDefaults]);

  useEffect(() => {
    if (!configSelection.llm_profile_id || !configSelection.embedding_profile_id) {
      return;
    }
    resolveEmbedSnapshot(configSelection).catch(() => {});
  }, [
    configSelection.llm_profile_id,
    configSelection.embedding_profile_id,
    configSelection.prompt_profile_id,
  ]);

  const handleFileSelect = (event) => {
    const selectedFiles = Array.from(event.target.files);
    uploadFiles(selectedFiles);
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (event) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    const droppedFiles = Array.from(event.dataTransfer.files);
    uploadFiles(droppedFiles);
  };

  const uploadFiles = async (filesToUpload) => {
    if (filesToUpload.length === 0) {
return;
}

    setIsUploading(true);
    const formData = new FormData();

    filesToUpload.forEach(file => {
      formData.append('files', file);
    });

    try {
      const response = await fetch(`${SERVER_URL}/files/upload`, {
        method: 'POST',
        body: formData,
      });

      const data = await response.json();

      if (data.files) {
        const successCount = data.files.filter(f => f.status === 'uploaded').length;
        const errorCount = data.files.filter(f => f.status === 'error').length;

        if (successCount > 0) {
          showNotification(t('files.upload_success', { count: successCount }), 'success');
          fetchFiles();
        }

        if (errorCount > 0) {
          showNotification(t('files.upload_failed', { count: errorCount }), 'error');
        }
      }
    } catch (error) {
      showNotification(t('files.upload_error'), 'error');
    } finally {
      setIsUploading(false);
    }
  };

  const handleFileSelection = (fileId) => {
    const newSelection = new Set(selectedFiles);
    if (newSelection.has(fileId)) {
      newSelection.delete(fileId);
    } else {
      newSelection.add(fileId);
    }
    setSelectedFiles(newSelection);
  };

  const handleSelectAll = () => {
    if (selectedFiles.size === files.length) {
      setSelectedFiles(new Set());
    } else {
      setSelectedFiles(new Set(files.map(f => f.file_id)));
    }
  };

  const handleEmbedDocuments = async () => {
    if (selectedFiles.size === 0) {
      showNotification(t('files.select_files_first'), 'warning');
      return;
    }

    if (!isCurrentEmbeddingCompatible()) {
      showNotification('当前 Embedding 配置与所选知识库不兼容，请先切换为兼容配置。', 'error');
      return;
    }

    setIsEmbedding(true);
    setEmbeddingProgress({});
    setProgressDetails({});
    setLogs([]); // 清空之前的日志
    setShowLogs(true); // 显示日志面板

    try {
      const resolved = resolvedSnapshot || (await resolveEmbedSnapshot(configSelection));
      const response = await fetch(`${SERVER_URL}/files/embed-with-progress`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          file_ids: Array.from(selectedFiles),
          chunk_size: chunkSize,
          chunk_overlap: chunkOverlap,
          config_selection: configSelection,
          resolved_snapshot: resolved,
        }),
      });

      const data = await response.json();

      if (data.processing) {
        showNotification(t('files.start_processing', { count: data.total_files }), 'info');
        // 嵌入状态和进度将通过WebSocket更新
      } else {
        setIsEmbedding(false);
        showNotification(t('files.processing_failed'), 'error');
      }
    } catch (error) {
      setIsEmbedding(false);
      showNotification(t('files.embedding_failed'), 'error');
    }
  };

  const handleDeleteFile = async (fileId) => {
    try {
      const response = await fetch(`${SERVER_URL}/files/${fileId}`, {
        method: 'DELETE',
      });

      if (response.ok) {
        showNotification(t('files.delete_success'), 'success');
        fetchFiles();
        setSelectedFiles(prev => {
          const newSet = new Set(prev);
          newSet.delete(fileId);
          return newSet;
        });
      }
    } catch (error) {
      showNotification(t('files.delete_failed'), 'error');
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) {
return '0 Bytes';
}
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  const formatDate = (dateString) => {
    return new Date(dateString).toLocaleString('zh-CN');
  };

  return (
    <div className="min-h-screen">
      <div className="max-w-7xl mx-auto">

        {/* 通知组件 */}
        {notification && (
          <div className={`fixed top-10 right-4 z-50 p-4 rounded-lg shadow-lg transition-all duration-300 ${notification.type === 'success' ? 'bg-green-500 text-white' :
            notification.type === 'error' ? 'bg-red-500 text-white' :
              notification.type === 'warning' ? 'bg-yellow-500 text-white' :
                'bg-blue-500 text-white'
            }`}>
            {notification.message}
          </div>
        )}

        {/* 文件上传区域 */}
        <div className="bg-white rounded-xl p-6 mb-8">
          <div className="text-2xl font-semibold text-gray-900 mb-4">{t('files.upload_document')}</div>

          <div
            className={`border-3 border-dashed rounded-xl p-2 text-center transition-all duration-300 ${isDragging
              ? 'border-blue-500 bg-blue-50'
              : 'border-gray-300 hover:border-blue-400 hover:bg-gray-50'
              }`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              onChange={handleFileSelect}
              className="hidden"
              accept=".txt,.pdf,.docx,.md"
            />

            <h3 className="text-xl font-semibold text-gray-700 mb-2">
              {isDragging ? t('files.release_files') : t('files.drag_drop_files')}
            </h3>
            <p className="text-gray-500 mb-4">
              {t('files.supported_formats')}
            </p>

            {isUploading && (
              <div className="flex items-center justify-center space-x-2">
                <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-500"></div>
                <span className="text-blue-600">{t('files.uploading')}</span>
              </div>
            )}
          </div>
        </div>

        {/* 文件列表和操作区域 */}
        <div className="bg-white rounded-xl p-6">
          <div className="flex justify-between items-center mb-6">
            <div className="text-2xl font-semibold text-gray-900">{t('files.document_list')}</div>
            <div className="flex space-x-3">
              <button
                onClick={handleSelectAll}
                className="px-4 py-2 text-sm border-0 font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
              >
                {selectedFiles.size === files.length ? t('files.deselect_all') : t('files.select_all')}
              </button>
              <button
                onClick={handleEmbedDocuments}
                disabled={selectedFiles.size === 0 || isEmbedding || configResolving || !isCurrentEmbeddingCompatible()}
                className={`border-0 px-6 py-2 text-sm font-medium rounded-lg transition-all ${selectedFiles.size === 0 || isEmbedding || configResolving || !isCurrentEmbeddingCompatible()
                  ? 'bg-gray-300 text-gray-500 cursor-not-allowed'
                  : 'bg-blue-600 hover:bg-blue-700 text-white shadow-lg hover:shadow-xl'
                  }`}
              >
                {isEmbedding ? (
                  <div className="flex items-center space-x-2">
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
                    <span>{t('files.processing')}</span>
                  </div>
                ) : (
                    `${t('files.embed_documents')} (${selectedFiles.size})`
                )}
              </button>
              {isEmbedding && (
                <button
                  onClick={() => {
                    setIsEmbedding(false);
                    setEmbeddingProgress({});
                    setProgressDetails({});
                    showNotification(t('files.processing_cancelled'), 'warning');
                  }}
                  className="border-0 px-4 py-2 text-sm font-medium rounded-lg bg-red-600 hover:bg-red-700 text-white transition-colors"
                >
                  {t('files.cancel_processing')}
                </button>
              )}
            </div>
          </div>

          {files.length === 0 ? (
            <div className="text-center py-12">
              <div className="text-4xl text-gray-300 mb-4">📄</div>
              <p className="text-gray-500">{t('files.no_documents')}</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-gray-200">
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.select')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.filename')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.database')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.size')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.upload_time')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.status')}</th>
                      <th className="text-left py-3 px-4 font-semibold text-gray-700">{t('files.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {files.map((file) => (
                    <tr key={file.file_id} className="border-b border-gray-100 hover:bg-gray-50 transition-colors">
                      <td className="py-3 px-4">
                        <input
                          type="checkbox"
                          checked={selectedFiles.has(file.file_id)}
                          onChange={() => handleFileSelection(file.file_id)}
                          className="w-4 h-4 text-blue-600 bg-gray-100 border-gray-300 rounded focus:ring-blue-500"
                        />
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex items-center space-x-3">
                          <span className="font-medium text-gray-900">{file.filename}</span>
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <span className="px-2 py-1 text-xs font-medium rounded-full bg-gray-100 text-gray-800">
                          {file.database_name || t('files.default_db')}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-gray-600">{formatFileSize(file.file_size)}</td>
                      <td className="py-3 px-4 text-gray-600">{formatDate(file.upload_time)}</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-1 text-xs font-medium rounded-full ${file.status === 'uploaded' ? 'bg-green-100 text-green-800' :
                          file.status === 'embedded' ? 'bg-blue-100 text-blue-800' :
                            'bg-gray-100 text-gray-800'
                          }`}>
                          {file.status === 'uploaded' ? t('files.uploaded') :
                            file.status === 'embedded' ? t('files.embedded') : file.status}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <button
                          onClick={() => handleDeleteFile(file.file_id)}
                          className="text-red-600 hover:text-red-800 font-medium text-sm transition-colors"
                        >
                          {t('files.delete')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* 进度显示面板 */}
        {null && (
          <div className="bg-white rounded-xl shadow-lg p-6 mt-6">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">{t('files.processing_progress')}</h3>

            {/* 总体进度条 */}
            {embeddingProgress.total && (
              <div className="mb-6">
                <div className="flex justify-between items-center mb-2">
                  <span className="text-sm font-medium text-gray-700">{t('files.overall_progress')}</span>
                  <span className="text-sm text-gray-500">
                    {embeddingProgress.current || 0}/{embeddingProgress.total}
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2.5">
                  <div
                    className="bg-blue-600 h-2.5 rounded-full transition-all duration-300"
                    style={{ width: `${embeddingProgress.percentage || 0}%` }}
                  ></div>
                </div>
                <p className="text-sm text-gray-600 mt-2">{embeddingProgress.message}</p>
              </div>
            )}

            {/* 详细进度信息 */}
            {/* {Object.keys(progressDetails).length > 0 && (
              <div className="space-y-3">
                <h4 className="text-md font-medium text-gray-800">处理详情</h4>
                {Object.entries(progressDetails).map(([fileId, details]) => (
                  <div key={fileId} className="bg-gray-50 rounded-lg p-4">
                    <div className="flex items-center space-x-3">
                      <div className="flex-shrink-0">
                        {details.stage === 'reading' && (
                          <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-blue-500"></div>
                        )}
                        {details.stage === 'embedding' && (
                          <div className="animate-pulse rounded-full h-5 w-5 bg-blue-500"></div>
                        )}
                        {details.error && (
                          <div className="rounded-full h-5 w-5 bg-red-500 flex items-center justify-center">
                            <span className="text-white text-xs">!</span>
                          </div>
                        )}
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center space-x-2">
                          <p className="text-sm font-medium text-gray-900">{details.filename}</p>
                          {details.database_name && (
                            <span className="px-2 py-1 text-xs font-medium rounded-full bg-blue-100 text-blue-800">
                              {details.database_name}
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-gray-600">{details.message}</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )} */}
          </div>
        )}

        {/* 日志显示面板 */}
        {(isEmbedding || showLogs) && logs.length > 0 && (
          <div className="bg-white rounded-xl shadow-lg p-6 mt-6">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-lg font-semibold text-gray-900">{t('files.processing_logs')}</h3>
              <div className="flex space-x-2">
                <button
                  onClick={() => setLogs([])}
                  className="px-3 py-1 text-sm border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
                >
                  {t('files.clear_logs')}
                </button>
                <button
                  onClick={() => setShowLogs(!showLogs)}
                  className="px-3 py-1 text-sm border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
                >
                  {showLogs ? t('files.hide_logs') : t('files.show_logs')}
                </button>
              </div>
            </div>

            {showLogs && (
              <div className="bg-gray-900 rounded-lg p-4 h-80 overflow-y-auto font-mono text-sm">
                {logs.map((log) => (
                  <div key={log.id} className="flex space-x-3 mb-1">
                    <span className="text-white break-all">{log.message}</span>
                  </div>
                ))}
                <div ref={logsEndRef} />
              </div>
            )}
          </div>
        )}

        {/* 嵌入配置面板 */}
        {selectedFiles.size > 0 && !isEmbedding && (
          <div className="bg-white rounded-xl shadow-lg p-6 mt-6">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">{t('files.embedding_settings')}</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">LLM 配置</label>
                <select
                  value={configSelection.llm_profile_id}
                  disabled={configLoading}
                  onChange={(e) =>
                    setConfigSelection(prev => ({
                      ...prev,
                      llm_profile_id: e.target.value,
                    }))
                  }
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  {llmProfiles.map(profile => (
                    <option key={profile.llm_profile_id} value={profile.llm_profile_id}>
                      {profile.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">Embedding 配置</label>
                <select
                  value={configSelection.embedding_profile_id}
                  disabled={configLoading}
                  onChange={(e) =>
                    setConfigSelection(prev => ({
                      ...prev,
                      embedding_profile_id: e.target.value,
                    }))
                  }
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  {(getCompatibleEmbeddingProfiles().length > 0 ||
                  getSelectedDatabaseNames().every(
                    databaseName =>
                      !knowledgeProfiles[databaseName]?.profile?.embedding &&
                      !knowledgeProfiles[databaseName]?.detected_embedding
                  )
                    ? getCompatibleEmbeddingProfiles()
                    : embeddingProfiles
                  ).map(profile => (
                    <option key={profile.embedding_profile_id} value={profile.embedding_profile_id}>
                      {profile.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">Prompt 配置</label>
                <select
                  value={configSelection.prompt_profile_id}
                  disabled={configLoading}
                  onChange={(e) =>
                    setConfigSelection(prev => ({
                      ...prev,
                      prompt_profile_id: e.target.value,
                    }))
                  }
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  {promptProfiles.map(profile => (
                    <option key={profile.prompt_profile_id} value={profile.prompt_profile_id}>
                      {profile.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">{t('files.chunk_size')}</label>
                <input
                  type="number"
                  value={chunkSize}
                  onChange={(e) => setChunkSize(Number(e.target.value) || 0)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">{t('files.overlap_length')}</label>
                <input
                  type="number"
                  value={chunkOverlap}
                  onChange={(e) => setChunkOverlap(Number(e.target.value) || 0)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <div className="mt-4 flex flex-wrap gap-3 text-xs text-gray-600">
              <button
                type="button"
                onClick={() => {
                  window.location.hash = '#/Experiments/config-center';
                }}
                className="px-3 py-1 rounded-full font-medium bg-blue-50 text-blue-700 hover:bg-blue-100 transition"
              >
                打开配置中心
              </button>
              <span
                className={`px-3 py-1 rounded-full font-medium ${
                  isCurrentEmbeddingCompatible()
                    ? 'bg-emerald-100 text-emerald-700'
                    : 'bg-red-100 text-red-700'
                }`}
              >
                兼容状态: {isCurrentEmbeddingCompatible() ? '已匹配' : '不兼容'}
              </span>
              <span className="px-3 py-1 rounded-full bg-gray-100 text-gray-700">
                目标数据库: {getSelectedDatabaseNames().join(', ') || '未选择'}
              </span>
              {configResolving && (
                <span className="px-3 py-1 rounded-full bg-blue-100 text-blue-700">
                  解析快照中...
                </span>
              )}
            </div>

            <div className="mt-4 rounded-lg bg-gray-50 p-4 space-y-3">
              <div className="text-sm font-medium text-gray-800">
                本次将写入数据库: {getSelectedDatabaseNames().join(', ') || '未选择'}
              </div>
              <div className="text-sm text-gray-600">
                知识库配置快照将保存到每个数据库目录下的 `knowledge_profile.json` 与 `last_embed_job.json`
              </div>
              {resolvedSnapshot && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">实际 LLM</div>
                    <div className="mt-1 text-sm text-gray-800">
                      {resolvedSnapshot?.llm?.model_name || '未解析'}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">实际 Embedding</div>
                    <div className="mt-1 text-sm text-gray-800">
                      {resolvedSnapshot?.embedding?.model_name || '未解析'}
                      {resolvedSnapshot?.embedding?.embedding_dim
                        ? ` / ${resolvedSnapshot.embedding.embedding_dim}维`
                        : ''}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-xs font-semibold uppercase tracking-wide text-gray-500">Prompt 来源</div>
                    <div className="mt-1 text-sm text-gray-800">
                      {resolvedSnapshot?.source_assets?.prompt_profile?.name || '默认/未绑定'}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {getSelectedDatabaseNames().length > 0 && (
              <div className="mt-4 space-y-2">
                {getSelectedDatabaseNames().map(databaseName => {
                  const profile = knowledgeProfiles[databaseName];
                  const detectedEmbedding = profile?.profile?.embedding || profile?.detected_embedding;
                  return (
                    <div
                      key={databaseName}
                      className="rounded-lg border border-gray-200 bg-white px-4 py-3 text-sm text-gray-700"
                    >
                      <div className="font-medium text-gray-900">{databaseName}</div>
                      <div className="mt-1 text-xs text-gray-500">
                        画像状态: {profile?.status || 'unknown'}
                        {detectedEmbedding
                          ? `，Embedding: ${detectedEmbedding.model_name || '未知模型'}${
                              detectedEmbedding.embedding_dim ? ` / ${detectedEmbedding.embedding_dim}维` : ''
                            }`
                          : '，尚未检测到已有向量配置'}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {configError && (
              <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                {configError}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default DocumentManager;
