import React, { useEffect, useState } from 'react'
import axios from 'axios'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, PieChart, Pie, Cell } from 'recharts'

type CaseRecord = {
  id: number;
  source_name?: string;
  article: string;
  genders: string[];
  aggravating: string[];
  mitigating: string[];
  means: string[];
  service_position_abuse: boolean;
  raw_excerpt: string;
  created_at: string;
}

type Stats = {
  total_272: number;
  genders: Record<string, number>;
  aggravating: Record<string, number>;
  mitigating: Record<string, number>;
  means: Record<string, number>;
  service_position_abuse_count: number;
}

const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042', '#8884d8', '#82ca9d']

export default function App() {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [cases, setCases] = useState<CaseRecord[]>([])
  const [filteredCases, setFilteredCases] = useState<CaseRecord[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [loading, setLoading] = useState(false)
  const [bulkLoading, setBulkLoading] = useState(false)
  const [selectedCase, setSelectedCase] = useState<CaseRecord | null>(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [filterMeans, setFilterMeans] = useState<string>('')
  const [filterGender, setFilterGender] = useState<string>('')
  const [activeTab, setActiveTab] = useState<'cases' | 'stats'>('cases')
  const [migrating, setMigrating] = useState(false)

  const loadData = async () => {
    const [casesRes, statsRes] = await Promise.all([
      axios.get<CaseRecord[]>('/api/cases?limit=500'),
      axios.get<Stats>('/api/stats')
    ])
    setCases(casesRes.data)
    setFilteredCases(casesRes.data)
    setStats(statsRes.data)
  }

  useEffect(() => {
    loadData()
  }, [])

  useEffect(() => {
    let filtered = [...cases]
    
    if (searchTerm) {
      const term = searchTerm.toLowerCase()
      filtered = filtered.filter(c => 
        (c.source_name?.toLowerCase().includes(term)) ||
        c.means.some(m => m.toLowerCase().includes(term)) ||
        c.aggravating.some(a => a.toLowerCase().includes(term)) ||
        c.mitigating.some(m => m.toLowerCase().includes(term)) ||
        c.raw_excerpt.toLowerCase().includes(term)
      )
    }
    
    if (filterMeans) {
      filtered = filtered.filter(c => c.means.some(m => m.toLowerCase().includes(filterMeans.toLowerCase())))
    }
    
    if (filterGender) {
      filtered = filtered.filter(c => c.genders.includes(filterGender))
    }
    
    setFilteredCases(filtered)
  }, [cases, searchTerm, filterMeans, filterGender])

  const onAnalyze = async () => {
    if (!text && !file) return
    setLoading(true)
    try {
      const form = new FormData()
      if (text) form.append('text', text)
      if (file) form.append('file', file)
      await axios.post('/api/analyze', form)
      setText('')
      setFile(null)
      await loadData()
    } catch (e) {
      console.error('Ошибка анализа:', e)
    } finally {
      setLoading(false)
    }
  }

  const onProcessAll = async () => {
    if (bulkLoading) return
    setBulkLoading(true)
    try {
      await axios.post('/api/process_all')
      await loadData()
    } catch (e) {
      console.error('Ошибка обработки:', e)
    } finally {
      setBulkLoading(false)
    }
  }

  const onMigrate = async () => {
    if (migrating) return
    if (!confirm('Запустить миграцию? Это очистит средства от упоминаний служебного положения и проставит флаги в существующих данных.')) {
      return
    }
    setMigrating(true)
    try {
      const result = await axios.post('/api/migrate_service_position')
      alert(`Миграция завершена. Обновлено дел: ${result.data.updated} из ${result.data.total}`)
      await loadData()
    } catch (e) {
      console.error('Ошибка миграции:', e)
      alert('Ошибка при миграции. Проверьте консоль.')
    } finally {
      setMigrating(false)
    }
  }

  const uniqueMeans = Array.from(new Set(cases.flatMap(c => c.means))).filter(Boolean).sort()

  return (
    <div style={{ 
      maxWidth: 1400, 
      margin: '0 auto', 
      padding: '24px', 
      fontFamily: 'system-ui, -apple-system, sans-serif',
      backgroundColor: '#f5f5f5',
      minHeight: '100vh'
    }}>
      <div style={{
        backgroundColor: 'white',
        borderRadius: 12,
        padding: 24,
        marginBottom: 24,
        boxShadow: '0 2px 8px rgba(0,0,0,0.1)'
      }}>
        <h1 style={{ marginTop: 0, marginBottom: 20, color: '#1a1a1a' }}>
          Аналитика приговоров
        </h1>
        
        <div style={{ display: 'grid', gap: 16, gridTemplateColumns: '1fr 280px' }}>
          <div>
            <textarea
              placeholder="Вставьте текст приговора или загрузите .txt файл..."
              value={text}
              onChange={e => setText(e.target.value)}
              rows={8}
              style={{ 
                width: '90%', 
                padding: 12,
                border: '1px solid #ddd',
                borderRadius: 8,
                fontSize: 14,
                resize: 'vertical'
              }}
            />
          </div>
          <div>
            <div style={{ marginBottom: 12 }}>
              <label style={{ display: 'block', marginBottom: 8, fontSize: 14, fontWeight: 500 }}>
                Загрузить файл:
              </label>
              <input 
                type="file" 
                accept=".txt" 
                onChange={e => setFile(e.target.files?.[0] || null)}
                style={{ width: '100%', fontSize: 13 }}
              />
              {file && <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>{file.name}</div>}
            </div>
            <button 
              onClick={onAnalyze} 
              disabled={loading || (!text && !file)}
              style={{ 
                width: '100%',
                padding: '12px',
                backgroundColor: loading ? '#ccc' : '#007bff',
                color: 'white',
                border: 'none',
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 500,
                cursor: loading || (!text && !file) ? 'not-allowed' : 'pointer',
                marginBottom: 8
              }}
            >
              {loading ? '⏳ Обработка...' : '🔍 Анализировать'}
            </button>
            <button 
              onClick={onProcessAll} 
              disabled={bulkLoading}
              style={{ 
                width: '100%',
                padding: '12px',
                backgroundColor: bulkLoading ? '#ccc' : '#28a745',
                color: 'white',
                border: 'none',
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 500,
                cursor: bulkLoading ? 'not-allowed' : 'pointer'
              }}
            >
              {bulkLoading ? '⏳ Обработка всех...' : '📦 Обработать все'}
            </button>
          </div>
        </div>
      </div>

      <div style={{
        backgroundColor: 'white',
        borderRadius: 12,
        padding: 24,
        boxShadow: '0 2px 8px rgba(0,0,0,0.1)'
      }}>
        <div style={{ display: 'flex', gap: 16, marginBottom: 20, borderBottom: '2px solid #eee' }}>
          <button
            onClick={() => setActiveTab('cases')}
            style={{
              padding: '12px 24px',
              border: 'none',
              background: activeTab === 'cases' ? '#007bff' : 'transparent',
              color: activeTab === 'cases' ? 'white' : '#666',
              cursor: 'pointer',
              borderRadius: '8px 8px 0 0',
              fontWeight: 500,
              fontSize: 15
            }}
          >
            📋 Дела ({filteredCases.length})
          </button>
          <button
            onClick={() => setActiveTab('stats')}
            style={{
              padding: '12px 24px',
              border: 'none',
              background: activeTab === 'stats' ? '#007bff' : 'transparent',
              color: activeTab === 'stats' ? 'white' : '#666',
              cursor: 'pointer',
              borderRadius: '8px 8px 0 0',
              fontWeight: 500,
              fontSize: 15
            }}
          >
            📊 Статистика
          </button>
        </div>

        {activeTab === 'cases' && (
          <>
            <div style={{ marginBottom: 20, display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr', gap: 12 }}>
              <input
                type="text"
                placeholder="🔍 Поиск по тексту, средствам, обстоятельствам..."
                value={searchTerm}
                onChange={e => setSearchTerm(e.target.value)}
                style={{
                  padding: '10px 12px',
                  border: '1px solid #ddd',
                  borderRadius: 8,
                  fontSize: 14
                }}
              />
              <select
                value={filterMeans}
                onChange={e => setFilterMeans(e.target.value)}
                style={{
                  padding: '10px 12px',
                  border: '1px solid #ddd',
                  borderRadius: 8,
                  fontSize: 14
                }}
              >
                <option value="">Все средства</option>
                {uniqueMeans.map(m => (
                  <option key={m} value={m}>{m.length > 30 ? m.substring(0, 30) + '...' : m}</option>
                ))}
              </select>
              <select
                value={filterGender}
                onChange={e => setFilterGender(e.target.value)}
                style={{
                  padding: '10px 12px',
                  border: '1px solid #ddd',
                  borderRadius: 8,
                  fontSize: 14
                }}
              >
                <option value="">Все полы</option>
                <option value="male">Мужской</option>
                <option value="female">Женский</option>
                <option value="unknown">Неизвестно</option>
              </select>
              <button
                onClick={() => {
                  setSearchTerm('')
                  setFilterMeans('')
                  setFilterGender('')
                }}
                style={{
                  padding: '10px 16px',
                  border: '1px solid #ddd',
                  borderRadius: 8,
                  fontSize: 14,
                  backgroundColor: '#f8f9fa',
                  cursor: 'pointer'
                }}
              >
                Сбросить
              </button>
            </div>

            <div style={{ 
              display: 'grid', 
              gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', 
              gap: 16 
            }}>
              {filteredCases.map(c => (
                <div
                  key={c.id}
                  onClick={() => setSelectedCase(c)}
                  style={{
                    border: '1px solid #e0e0e0',
                    borderRadius: 12,
                    padding: 16,
                    cursor: 'pointer',
                    backgroundColor: '#fafafa',
                    transition: 'all 0.2s'
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)'
                    e.currentTarget.style.transform = 'translateY(-2px)'
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.boxShadow = 'none'
                    e.currentTarget.style.transform = 'translateY(0)'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: 12 }}>
                    <div>
                      <div style={{ fontSize: 18, fontWeight: 600, color: '#1a1a1a', marginBottom: 4 }}>
                        Дело #{c.id}
                      </div>
                      <div style={{ fontSize: 12, color: '#666' }}>
                        {new Date(c.created_at).toLocaleDateString('ru-RU')}
                      </div>
                    </div>
                    <div style={{
                      padding: '4px 12px',
                      backgroundColor: c.article === '272' ? '#28a745' : '#6c757d',
                      color: 'white',
                      borderRadius: 16,
                      fontSize: 12,
                      fontWeight: 500
                    }}>
                      ст. {c.article}
                    </div>
                  </div>
                  
                  {c.source_name && (
                    <div style={{ fontSize: 12, color: '#888', marginBottom: 8, wordBreak: 'break-word' }}>
                      {c.source_name.length > 50 ? c.source_name.substring(0, 50) + '...' : c.source_name}
                    </div>
                  )}

                  <div style={{ marginTop: 12 }}>
                    <div style={{ fontSize: 12, fontWeight: 600, color: '#555', marginBottom: 4 }}>Пол:</div>
                    <div style={{ fontSize: 13, marginBottom: 8 }}>
                      {c.genders.length ? c.genders.map(g => 
                        g === 'male' ? '👨 Мужской' : 
                        g === 'female' ? '👩 Женский' : 
                        '❓ Неизвестно'
                      ).join(', ') : '—'}
                    </div>

                    <div style={{ fontSize: 12, fontWeight: 600, color: '#555', marginBottom: 4 }}>Средства:</div>
                    <div style={{ fontSize: 12, marginBottom: 8, color: '#333' }}>
                      {c.means.length ? (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                          {c.means.slice(0, 3).map((m, i) => (
                            <span key={i} style={{
                              padding: '2px 8px',
                              backgroundColor: '#e3f2fd',
                              borderRadius: 4,
                              fontSize: 11
                            }}>
                              {m.length > 25 ? m.substring(0, 25) + '...' : m}
                            </span>
                          ))}
                          {c.means.length > 3 && <span style={{ fontSize: 11, color: '#666' }}>+{c.means.length - 3}</span>}
                        </div>
                      ) : '—'}
                    </div>

                    <div style={{ fontSize: 12, fontWeight: 600, color: '#555', marginBottom: 4 }}>
                      Использование служебного положения:
                    </div>
                    <div style={{ fontSize: 12, marginBottom: 8 }}>
                      {c.service_position_abuse ? (
                        <span style={{
                          padding: '4px 8px',
                          backgroundColor: '#fff3cd',
                          color: '#856404',
                          borderRadius: 4,
                          fontSize: 11,
                          fontWeight: 500
                        }}>
                          ✓ Да
                        </span>
                      ) : (
                        <span style={{ color: '#999' }}>—</span>
                      )}
                    </div>

                    <div style={{ fontSize: 12, fontWeight: 600, color: '#555', marginBottom: 4 }}>Отягчающие:</div>
                    <div style={{ fontSize: 12, marginBottom: 8, color: '#d32f2f' }}>
                      {c.aggravating.length ? c.aggravating.slice(0, 2).join(', ') + (c.aggravating.length > 2 ? '...' : '') : '—'}
                    </div>

                    <div style={{ fontSize: 12, fontWeight: 600, color: '#555', marginBottom: 4 }}>Смягчающие:</div>
                    <div style={{ fontSize: 12, color: '#388e3c' }}>
                      {c.mitigating.length ? c.mitigating.slice(0, 2).join(', ') + (c.mitigating.length > 2 ? '...' : '') : '—'}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {filteredCases.length === 0 && (
              <div style={{ textAlign: 'center', padding: 40, color: '#999' }}>
                Дела не найдены
              </div>
            )}
          </>
        )}

        {activeTab === 'stats' && stats && (
          <div style={{ display: 'grid', gap: 24 }}>
            <div style={{ marginBottom: 16 }}>
              {/* <button
                onClick={onMigrate}
                disabled={migrating}
                style={{
                  padding: '10px 20px',
                  backgroundColor: migrating ? '#ccc' : '#ffc107',
                  color: '#000',
                  border: 'none',
                  borderRadius: 8,
                  fontSize: 14,
                  fontWeight: 500,
                  cursor: migrating ? 'not-allowed' : 'pointer'
                }}
              >
                {migrating ? '⏳ Миграция...' : '🔄 Мигрировать данные (очистить средства от служебного положения)'}
              </button> */}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 16, marginBottom: 24 }}>
              <div style={{ 
                padding: 20, 
                backgroundColor: '#f8f9fa', 
                borderRadius: 12,
                textAlign: 'center'
              }}>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#007bff' }}>
                  {stats.total_272}
                </div>
                <div style={{ fontSize: 16, color: '#666', marginTop: 4 }}>
                  дел по ст. 272 УК РФ
                </div>
              </div>
              <div style={{ 
                padding: 20, 
                backgroundColor: '#fff3cd', 
                borderRadius: 12,
                textAlign: 'center'
              }}>
                <div style={{ fontSize: 32, fontWeight: 700, color: '#856404' }}>
                  {stats.service_position_abuse_count}
                </div>
                <div style={{ fontSize: 16, color: '#666', marginTop: 4 }}>
                  с использованием служебного положения
                </div>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(400px, 1fr))', gap: 24 }}>
              <div>
                <h3 style={{ marginTop: 0, marginBottom: 16 }}>Пол преступников</h3>
                <div style={{ height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={Object.entries(stats.genders).map(([name, value]) => ({ 
                          name: name === 'male' ? 'Мужской' : name === 'female' ? 'Женский' : 'Неизвестно',
                          value 
                        }))}
                        cx="50%"
                        cy="50%"
                        labelLine={false}
                        label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(0)}%`}
                        outerRadius={100}
                        fill="#8884d8"
                        dataKey="value"
                      >
                        {Object.entries(stats.genders).map((entry, index) => (
                          <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <h3 style={{ marginTop: 0, marginBottom: 16 }}>Средства совершения (топ-10)</h3>
                <div style={{ height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart 
                      data={Object.entries(stats.means)
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 10)
                        .map(([name, value]) => ({ name: name.length > 20 ? name.substring(0, 20) + '...' : name, value }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" angle={-45} textAnchor="end" height={100} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#82ca9d" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <h3 style={{ marginTop: 0, marginBottom: 16 }}>Отягчающие обстоятельства (топ-10)</h3>
                <div style={{ height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart 
                      data={Object.entries(stats.aggravating)
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 10)
                        .map(([name, value]) => ({ name: name.length > 25 ? name.substring(0, 25) + '...' : name, value }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" angle={-45} textAnchor="end" height={100} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#ff7f50" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <h3 style={{ marginTop: 0, marginBottom: 16 }}>Смягчающие обстоятельства (топ-10)</h3>
                <div style={{ height: 280 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart 
                      data={Object.entries(stats.mitigating)
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 10)
                        .map(([name, value]) => ({ name: name.length > 25 ? name.substring(0, 25) + '...' : name, value }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" angle={-45} textAnchor="end" height={100} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="value" fill="#87cefa" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {selectedCase && (
        <div
          onClick={() => setSelectedCase(null)}
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: 'rgba(0,0,0,0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
            padding: 24
          }}
        >
          <div
            onClick={e => e.stopPropagation()}
            style={{
              backgroundColor: 'white',
              borderRadius: 16,
              padding: 32,
              maxWidth: 800,
              maxHeight: '90vh',
              overflow: 'auto',
              boxShadow: '0 8px 32px rgba(0,0,0,0.3)'
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
              <h2 style={{ margin: 0 }}>Дело #{selectedCase.id}</h2>
              <button
                onClick={() => setSelectedCase(null)}
                style={{
                  fontSize: 24,
                  border: 'none',
                  background: 'transparent',
                  cursor: 'pointer',
                  color: '#666'
                }}
              >
                ×
              </button>
            </div>

            <div style={{ marginBottom: 16 }}>
              <strong>Источник:</strong> {selectedCase.source_name || '—'}
            </div>
            <div style={{ marginBottom: 16 }}>
              <strong>Статья:</strong> {selectedCase.article}
            </div>
            <div style={{ marginBottom: 16 }}>
              <strong>Дата:</strong> {new Date(selectedCase.created_at).toLocaleString('ru-RU')}
            </div>

            <div style={{ marginBottom: 20 }}>
              <strong style={{ display: 'block', marginBottom: 8 }}>Пол(ы):</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {selectedCase.genders.map((g, i) => (
                  <span key={i} style={{
                    padding: '6px 12px',
                    backgroundColor: g === 'male' ? '#e3f2fd' : g === 'female' ? '#fce4ec' : '#f5f5f5',
                    borderRadius: 6
                  }}>
                    {g === 'male' ? '👨 Мужской' : g === 'female' ? '👩 Женский' : '❓ Неизвестно'}
                  </span>
                ))}
              </div>
            </div>

            <div style={{ marginBottom: 20 }}>
              <strong style={{ display: 'block', marginBottom: 8 }}>Средства:</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {selectedCase.means.map((m, i) => (
                  <span key={i} style={{
                    padding: '6px 12px',
                    backgroundColor: '#e8f5e9',
                    borderRadius: 6,
                    fontSize: 13
                  }}>
                    {m}
                  </span>
                ))}
              </div>
            </div>

            <div style={{ marginBottom: 20 }}>
              <strong style={{ display: 'block', marginBottom: 8 }}>Использование служебного положения:</strong>
              {selectedCase.service_position_abuse ? (
                <span style={{
                  padding: '8px 16px',
                  backgroundColor: '#fff3cd',
                  color: '#856404',
                  borderRadius: 8,
                  fontSize: 14,
                  fontWeight: 500,
                  display: 'inline-block'
                }}>
                  ✓ Да
                </span>
              ) : (
                <span style={{ color: '#999' }}>—</span>
              )}
            </div>

            <div style={{ marginBottom: 20 }}>
              <strong style={{ display: 'block', marginBottom: 8 }}>Отягчающие обстоятельства:</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {selectedCase.aggravating.length ? selectedCase.aggravating.map((a, i) => (
                  <span key={i} style={{
                    padding: '6px 12px',
                    backgroundColor: '#ffebee',
                    color: '#c62828',
                    borderRadius: 6,
                    fontSize: 13
                  }}>
                    {a}
                  </span>
                )) : <span style={{ color: '#999' }}>—</span>}
              </div>
            </div>

            <div style={{ marginBottom: 20 }}>
              <strong style={{ display: 'block', marginBottom: 8 }}>Смягчающие обстоятельства:</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {selectedCase.mitigating.length ? selectedCase.mitigating.map((m, i) => (
                  <span key={i} style={{
                    padding: '6px 12px',
                    backgroundColor: '#e8f5e9',
                    color: '#2e7d32',
                    borderRadius: 6,
                    fontSize: 13
                  }}>
                    {m}
                  </span>
                )) : <span style={{ color: '#999' }}>—</span>}
              </div>
            </div>

            <div>
              <strong style={{ display: 'block', marginBottom: 8 }}>Фрагмент текста:</strong>
              <div style={{
                padding: 16,
                backgroundColor: '#f5f5f5',
                borderRadius: 8,
                fontSize: 13,
                lineHeight: 1.6,
                maxHeight: 300,
                overflow: 'auto',
                whiteSpace: 'pre-wrap'
              }}>
                {selectedCase.raw_excerpt || '—'}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
