// ============================================================================
// GLOBAL STATE
// ============================================================================

let currentRole = 'analyst';
let conversationHistory = [];
let selectedItem = null;
let lastGeneratedMemo = null;
let lastGeneratedPPT = null;

// Store data globally by type
window.dealData = [];
window.lpData = [];
window.interactionData = [];
window.newsData = [];
window.marketData = [];
window.currentDealIdForLP = null;

const API_BASE = 'http://localhost:8000';

// ============================================================================
// INITIALIZATION
// ============================================================================

document.addEventListener('DOMContentLoaded', function() {
    console.log('✅ App initialized');
    initializeApp();
});

function initializeApp() {
    showWelcomeMessage();
    updateQuickActions();
    showDashboardPlaceholder();
}

// ============================================================================
// ROLE MANAGEMENT
// ============================================================================

function switchRole(role) {
    currentRole = role;
    
    document.getElementById('analystBtn').classList.remove('active');
    document.getElementById('fundraiserBtn').classList.remove('active');
    
    if (role === 'analyst') {
        document.getElementById('analystBtn').classList.add('active');
        document.getElementById('currentRole').textContent = 'Analyst Mode';
    } else {
        document.getElementById('fundraiserBtn').classList.add('active');
        document.getElementById('currentRole').textContent = 'Fundraiser Mode';
    }
    
    clearAllData();
    clearChat();
    showWelcomeMessage();
    updateQuickActions();
    showDashboardPlaceholder();
}

function clearAllData() {
    selectedItem = null;
    window.dealData = [];
    window.lpData = [];
    window.interactionData = [];
    window.newsData = [];
    window.marketData = [];
    window.currentDealIdForLP = null;
}

// ============================================================================
// WELCOME & QUICK ACTIONS
// ============================================================================

function showWelcomeMessage() {
    const welcomeMessages = {
        analyst: {
            text: `👋 <b>Welcome, Analyst!</b><br><br>
I can help you with:<br><br>
💼 <b>Deal Intelligence</b> - Top opportunities<br>
🗺️ <b>Market Analysis</b> - Best markets by sector<br>
📰 <b>Market News</b> - Latest industry trends<br>
📄 <b>Investment Memos</b> - IC-ready documents<br><br>
What would you like to explore?`,
            chips: [
                { text: '💼 Deals', query: 'Show top deals' },
                { text: '🗺️ Markets', query: 'Best markets for data centers' },
                { text: '📰 News', query: 'Recent real estate news' }
            ]
        },
        fundraiser: {
            text: `👋 <b>Welcome, Fundraiser!</b><br><br>
I can help you with:<br><br>
🎯 <b>LP Matching</b> - AI-powered matching<br>
📊 <b>LP Decks</b> - Personalized presentations<br>
💼 <b>Deals</b> - Investment opportunities<br>
📧 <b>LP Interactions</b> - Communication history<br><br>
Ready to match some LPs?`,
            chips: [
                { text: '🎯 Match LPs', query: 'Match LPs for Deal 1' },
                { text: '📧 Interactions', query: 'Show recent LP interactions' },
                { text: '💼 Deals', query: 'Show top deals' }
            ]
        }
    };

    const message = welcomeMessages[currentRole];
    addAIMessage(message.text, message.chips);
}

function updateQuickActions() {
    const container = document.getElementById('quickActions');
    
    const actions = {
        analyst: [
            { emoji: '💼', text: 'Deals', query: 'Show top deals' },
            { emoji: '🗺️', text: 'Markets', query: 'Best markets for multifamily' },
            { emoji: '📰', text: 'News', query: 'Latest real estate news' }
        ],
        fundraiser: [
            { emoji: '🎯', text: 'Match LPs', query: 'Match LPs for Deal 1' },
            { emoji: '📧', text: 'Interactions', query: 'Recent LP interactions' },
            { emoji: '💼', text: 'Deals', query: 'Show top deals' }
        ]
    };

    container.innerHTML = actions[currentRole]
        .map(action => `
            <div class="quick-action-chip" onclick="sendPredefinedMessage('${action.query}')">
                ${action.emoji} ${action.text}
            </div>
        `)
        .join('');
}

// ============================================================================
// CHAT FUNCTIONS
// ============================================================================

function sendMessage() {
    const input = document.getElementById('userInput');
    const message = input.value.trim();
    
    if (!message) return;

    addUserMessage(message);
    input.value = '';
    showTyping();
    routeMessage(message);
}

function sendPredefinedMessage(message) {
    addUserMessage(message);
    showTyping();
    routeMessage(message);
}

function handleKeyPress(event) {
    if (event.key === 'Enter') {
        sendMessage();
    }
}

// ============================================================================
// IMPROVED ROUTING
// ============================================================================

function routeMessage(message) {
    const msg = message.toLowerCase();

    // Priority 1: PPT/Deck generation (MUST CHECK FIRST)
    if ((msg.includes('deck') || msg.includes('presentation') || msg.includes('ppt') || msg.includes('generate deck')) && 
        (msg.match(/deal\s+\d+/i) && msg.match(/lp\s+\d+/i))) {
        
        handlePPTGeneration(message);
        return;
    }
    
    // Priority 2: Memo generation
    if (msg.includes('memo') && msg.match(/deal\s+\d+/i)) {
        handleMemoGeneration(message);
        return;
    } 
    
    // Priority 3: LP Matching
    if ((msg.includes('match') || msg.includes('find')) && msg.includes('lp') && msg.match(/deal\s+\d+/i)) {
        handleLPMatching(message);
        return;
    }
    
    // Priority 4: Use RAG chat handler for everything else
    handleChatQuery(message);
}

// ============================================================================
// MESSAGE DISPLAY
// ============================================================================

function addUserMessage(text) {
    const chatMessages = document.getElementById('chatMessages');
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message user';
    messageDiv.innerHTML = `
        <div class="message-content">${escapeHtml(text)}</div>
        <div class="message-avatar">👤</div>
    `;
    chatMessages.appendChild(messageDiv);
    scrollToBottom();
}

function addAIMessage(text, chips = null) {
    hideTyping();
    
    const chatMessages = document.getElementById('chatMessages');
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message ai';
    
    let chipsHTML = '';
    if (chips && chips.length > 0) {
        chipsHTML = `
            <div style="display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px;">
                ${chips.map(chip => `
                    <div class="quick-action-chip" onclick="sendPredefinedMessage('${chip.query}')">
                        ${chip.text}
                    </div>
                `).join('')}
            </div>
        `;
    }
    
    messageDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="message-content">${text}</div>
            ${chipsHTML}
        </div>
    `;
    
    chatMessages.appendChild(messageDiv);
    scrollToBottom();
}

function showTyping() {
    const chatMessages = document.getElementById('chatMessages');
    const typingDiv = document.createElement('div');
    typingDiv.className = 'message ai';
    typingDiv.id = 'typing-indicator';
    typingDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="message-content typing-indicator">
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
        </div>
    `;
    chatMessages.appendChild(typingDiv);
    scrollToBottom();
}

function hideTyping() {
    const typing = document.getElementById('typing-indicator');
    if (typing) typing.remove();
}

function scrollToBottom() {
    const chatMessages = document.getElementById('chatMessages');
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function clearChat() {
    document.getElementById('chatMessages').innerHTML = '';
    conversationHistory = [];
    selectedItem = null;
    lastGeneratedMemo = null;
    lastGeneratedPPT = null;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ============================================================================
// HANDLER: CHAT QUERY
// ============================================================================

async function handleChatQuery(message) {
    try {
        console.log('📤 Sending query:', message);
        
        const response = await fetch(`${API_BASE}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: message })
        });

        const result = await response.json();
        
        console.log('📥 RAG Response:', result);

        if (result.success) {
            // Show insights first
            if (result.insights) {
                addAIMessage(result.insights);
            }
            
            // Then show cards based on data type
            if (result.data && result.data.length > 0) {
                const dataType = result.type;
                console.log(`📊 Displaying ${result.data.length} ${dataType} cards`);
                
                if (dataType === 'deals') {
                    window.dealData = result.data;
                    result.data.forEach((deal, index) => {
                        addDealCard(deal, index);
                    });
                    addAIMessage('👉 <b>Click any card for details. Use action buttons below each card.</b>');
                } 
                else if (dataType === 'lps') {
                    window.lpData = result.data;
                    result.data.forEach((lp, index) => {
                        addLPCardSimple(lp, index);
                    });
                    addAIMessage('👉 <b>Click any card to view LP details →</b>');
                }
                else if (dataType === 'interactions') {
                    window.interactionData = result.data;
                    result.data.forEach((interaction, index) => {
                        addInteractionCard(interaction, index);
                    });
                    addAIMessage('👉 <b>Click any card to view interaction details →</b>');
                }
                else if (dataType === 'news') {
                    window.newsData = result.data;
                    result.data.forEach((news, index) => {
                        addNewsCard(news, index);
                    });
                    addAIMessage('👉 <b>Click any card to view news details →</b>');
                }
                else if (dataType === 'markets') {
                    window.marketData = result.data;
                    result.data.forEach((market, index) => {
                        addMarketCard(market, index);
                    });
                    addAIMessage('👉 <b>Click any card to view market details →</b>');
                }
            } else {
                console.warn('⚠️ No data in response');
                addAIMessage('No results found. Try a different query.');
            }
        } else {
            console.error('❌ Query failed:', result.error);
            addAIMessage(`❌ ${result.error || 'Could not process your query'}`);
        }
    } catch (error) {
        hideTyping();
        console.error('❌ Chat query error:', error);
        addAIMessage(`❌ Connection error: ${error.message}`);
    }
}

// ============================================================================
// CARD DISPLAY FUNCTIONS WITH ACTION BUTTONS
// ============================================================================

function addDealCard(deal, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectDeal(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">💼 ${deal.deal_name}</div>
                        <div class="card-subtitle">${deal.property_type} | ${deal.market_name}</div>
                    </div>
                    <div class="card-badge">${deal.score_value || 0}/100</div>
                </div>
                <div class="card-stats">
                    <div class="stat-item">
                        <span class="stat-label">Strategy:</span>
                        <span class="stat-value">${deal.strategy}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">IRR:</span>
                        <span class="stat-value">${deal.irr_pct}%</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">EM:</span>
                        <span class="stat-value">${deal.equity_multiple}x</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Region:</span>
                        <span class="stat-value">${deal.region}</span>
                    </div>
                </div>
            </div>
            
            <!-- Action Buttons Below Card -->
            <div style="display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap;">
                <button class="action-btn primary" style="font-size: 12px; padding: 6px 12px;" onclick="event.stopPropagation(); generateMemo(${deal.deal_id})">
                    📄 Generate Memo
                </button>
                ${currentRole === 'fundraiser' ? `
                <button class="action-btn secondary" style="font-size: 12px; padding: 6px 12px;" onclick="event.stopPropagation(); matchLPs(${deal.deal_id})">
                    🎯 Match LPs
                </button>
                ` : ''}
            </div>
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

function addLPCardSimple(lp, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    const score = lp.similarity_score ? Math.round(lp.similarity_score * 100) : 0;
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectLP(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">🤝 ${lp.lp_name}</div>
                        <div class="card-subtitle">${lp.lp_type}</div>
                    </div>
                    <div class="card-badge">${score}/100</div>
                </div>
                <div class="card-stats">
                    <div class="stat-item">
                        <span class="stat-label">AUM:</span>
                        <span class="stat-value">$${lp.aum_millions}M</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Strategy:</span>
                        <span class="stat-value">${lp.strategy_preference}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Geography:</span>
                        <span class="stat-value">${lp.geography_preference}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Sector:</span>
                        <span class="stat-value">${lp.sector_preference}</span>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

function addLPCardMatched(lp, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    const dealId = window.currentDealIdForLP;
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectLP(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">🤝 ${lp.lp_name}</div>
                        <div class="card-subtitle">${lp.lp_type}</div>
                    </div>
                    <div class="card-badge">${Math.round(lp.composite_score)}/100</div>
                </div>
                <div class="card-stats">
                    <div class="stat-item">
                        <span class="stat-label">Vector:</span>
                        <span class="stat-value">${lp.vector_similarity.toFixed(1)}%</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">ML Fit:</span>
                        <span class="stat-value">${Math.round(lp.ml_fit_score)}/100</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Strategy:</span>
                        <span class="stat-value">${lp.preferences.strategy}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Geography:</span>
                        <span class="stat-value">${lp.preferences.geography}</span>
                    </div>
                </div>
                <div style="margin-top: 10px; padding-top: 10px; border-top: 1px solid #D7CCC8; font-size: 12px;">
                    <b>Match:</b> ${lp.match_explanation}
                </div>
            </div>
            
            <!-- PPT Generation Button Below Card -->
            ${dealId ? `
            <div style="display: flex; gap: 8px; margin-top: 8px;">
                <button class="action-btn primary" style="font-size: 12px; padding: 6px 12px;" onclick="event.stopPropagation(); generatePPT(${dealId}, ${lp.lp_id})">
                    📊 Generate Deck
                </button>
            </div>
            ` : ''}
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

function addInteractionCard(interaction, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    const sentimentColor = interaction.sentiment === 'Positive' ? '#5D8B5F' : 
                          interaction.sentiment === 'Negative' ? '#B87A7A' : '#8A7565';
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectInteraction(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">📧 ${interaction.lp_name}</div>
                        <div class="card-subtitle">${interaction.interaction_type} - ${interaction.interaction_date}</div>
                    </div>
                    <div class="card-badge" style="background: ${sentimentColor};">${interaction.sentiment}</div>
                </div>
                <div class="card-stats">
                    <div class="stat-item" style="grid-column: 1 / -1;">
                        <span class="stat-label">Subject:</span>
                        <span class="stat-value">${interaction.subject}</span>
                    </div>
                    <div class="stat-item" style="grid-column: 1 / -1;">
                        <span class="stat-label">Topics:</span>
                        <span class="stat-value">${interaction.key_topics}</span>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

function addNewsCard(news, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectNews(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">📰 ${news.headline}</div>
                        <div class="card-subtitle">${news.source} - ${news.publish_date}</div>
                    </div>
                </div>
                <div class="card-stats">
                    <div class="stat-item">
                        <span class="stat-label">Sectors:</span>
                        <span class="stat-value">${news.relevant_sectors}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Strategies:</span>
                        <span class="stat-value">${news.relevant_strategies}</span>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

function addMarketCard(market, index) {
    const chatMessages = document.getElementById('chatMessages');
    const cardDiv = document.createElement('div');
    cardDiv.className = 'message ai';
    
    cardDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div style="flex: 1;">
            <div class="interactive-card" onclick="selectMarket(${index})">
                <div class="card-header">
                    <div>
                        <div class="card-title">🗺️ ${market.market_name}</div>
                        <div class="card-subtitle">${market.market_cluster} Market | ${market.region}</div>
                    </div>
                    <div class="card-badge">${market.avg_score}/100</div>
                </div>
                <div class="card-stats">
                    <div class="stat-item">
                        <span class="stat-label">Deals:</span>
                        <span class="stat-value">${market.deal_count}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Avg IRR:</span>
                        <span class="stat-value">${market.avg_irr_pct}%</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Top IRR:</span>
                        <span class="stat-value">${market.top_deal_irr}%</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">Region:</span>
                        <span class="stat-value">${market.region}</span>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    chatMessages.appendChild(cardDiv);
    scrollToBottom();
}

// ============================================================================
// HANDLER: MEMO GENERATION
// ============================================================================

async function handleMemoGeneration(message) {
    const dealIdMatch = message.match(/deal\s+(\d+)/i);
    if (!dealIdMatch) {
        hideTyping();
        addAIMessage('❌ Please specify a deal ID. Example: "Generate memo for Deal 1"');
        return;
    }

    const dealId = parseInt(dealIdMatch[1]);
    await generateMemo(dealId);
}

async function generateMemo(dealId) {
    showLoading('Generating Investment Memo...');

    try {
        const response = await fetch(`${API_BASE}/api/generate-memo/${dealId}`, {
            method: 'POST'
        });

        const result = await response.json();
        hideLoading();

        if (result.success) {
            lastGeneratedMemo = result;
            
            // Show success message with download button IN CHAT
            const chatMessages = document.getElementById('chatMessages');
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message ai';
            
            messageDiv.innerHTML = `
                <div class="message-avatar">🤖</div>
                <div style="flex: 1;">
                    <div class="message-content">
                        ✅ <b>Investment Memo Generated!</b><br><br>
                        📄 <b>Document:</b> ${result.filename}<br>
                        📊 <b>Deal ID:</b> ${dealId}<br>
                        ✨ <b>Status:</b> Ready for Download
                    </div>
                    <div style="margin-top: 12px;">
                        <button class="action-btn primary" onclick="downloadMemo()">
                            📥 Download Memo (PDF)
                        </button>
                    </div>
                </div>
            `;
            
            chatMessages.appendChild(messageDiv);
            scrollToBottom();
            
        } else {
            addAIMessage(`❌ Failed to generate memo: ${result.error}`);
        }
    } catch (error) {
        hideLoading();
        addAIMessage(`❌ Error generating memo: ${error.message}`);
    }
}

// ============================================================================
// HANDLER: LP MATCHING
// ============================================================================

async function handleLPMatching(message) {
    const dealIdMatch = message.match(/deal\s+(\d+)/i);
    if (!dealIdMatch) {
        hideTyping();
        addAIMessage('❌ Please specify a deal ID. Example: "Match LPs for Deal 1"');
        return;
    }

    const dealId = parseInt(dealIdMatch[1]);
    await matchLPs(dealId);
}

async function matchLPs(dealId) {
    showLoading('Matching LPs using AI...');

    try {
        const response = await fetch(`${API_BASE}/api/match-lps/${dealId}?top_n=5`, {
            method: 'POST'
        });

        const result = await response.json();
        hideLoading();

        if (result.success) {
            addAIMessage(`🎯 <b>Found ${result.total_matches} High-Fit LPs</b><br><br>
<b>Deal:</b> ${result.deal_name}<br>
<b>Method:</b> AI Vector Search + ML`);

            window.lpData = result.matched_lps;
            window.currentDealIdForLP = dealId;

            result.matched_lps.slice(0, 5).forEach((lp, index) => {
                addLPCardMatched(lp, index);
            });

            addAIMessage('👉 <b>Click "Generate Deck" button below each LP card to create presentation</b>');
        } else {
            addAIMessage(`❌ Failed to match LPs: ${result.error}`);
        }
    } catch (error) {
        hideLoading();
        addAIMessage(`❌ Error matching LPs: ${error.message}`);
    }
}

// ============================================================================
// HANDLER: PPT GENERATION
// ============================================================================

async function handlePPTGeneration(message) {
    const dealMatch = message.match(/deal\s+(\d+)/i);
    const lpMatch = message.match(/lp\s+(\d+)/i);

    if (!dealMatch || !lpMatch) {
        hideTyping();
        addAIMessage('❌ Please specify both IDs. Example: "Generate deck for Deal 1 LP 1"');
        return;
    }

    const dealId = parseInt(dealMatch[1]);
    const lpId = parseInt(lpMatch[1]);

    await generatePPT(dealId, lpId);
}

async function generatePPT(dealId, lpId) {
    showLoading('Generating LP Presentation...');

    try {
        const response = await fetch(`${API_BASE}/api/generate-presentation/${dealId}/${lpId}`, {
            method: 'POST'
        });

        const result = await response.json();
        hideLoading();

        if (result.success) {
            lastGeneratedPPT = result;
            
            // Show success message with download button IN CHAT
            const chatMessages = document.getElementById('chatMessages');
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message ai';
            
            messageDiv.innerHTML = `
                <div class="message-avatar">🤖</div>
                <div style="flex: 1;">
                    <div class="message-content">
                        ✅ <b>LP Presentation Generated!</b><br><br>
                        📊 <b>Document:</b> ${result.filename}<br>
                        💼 <b>Deal:</b> ${dealId} | <b>LP:</b> ${lpId}<br>
                        📄 <b>Slides:</b> ${result.slides}<br>
                        ✨ <b>Status:</b> Ready for Download
                    </div>
                    <div style="margin-top: 12px;">
                        <button class="action-btn primary" onclick="downloadPPT()">
                            📥 Download Presentation (PPTX)
                        </button>
                    </div>
                </div>
            `;
            
            chatMessages.appendChild(messageDiv);
            scrollToBottom();
            
        } else {
            addAIMessage(`❌ Failed to generate presentation: ${result.error}`);
        }
    } catch (error) {
        hideLoading();
        addAIMessage(`❌ Error generating presentation: ${error.message}`);
    }
}

// ============================================================================
// DASHBOARD PANEL SELECTION FUNCTIONS (Continued in next message due to length)
// ============================================================================

function showDashboardPlaceholder() {
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-placeholder">
            <div class="placeholder-icon">📊</div>
            <h2>Investment Dashboard</h2>
            <p>Select a card to view detailed analytics</p>
        </div>
    `;
}

function selectDeal(index) {
    if (!window.dealData || !window.dealData[index]) {
        console.error('Deal data not found at index:', index);
        return;
    }
    
    const deal = window.dealData[index];
    console.log('Selected deal:', deal);
    
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-header">
            <h2>💼 ${deal.deal_name}</h2>
            <p>${deal.property_type} | ${deal.strategy} Strategy</p>
        </div>

        <div class="metric-grid">
            <div class="metric-card">
                <h4>ML Score</h4>
                <div class="metric-large">${deal.score_value || 0}</div>
                <div class="metric-label">Out of 100</div>
            </div>
            <div class="metric-card">
                <h4>IRR</h4>
                <div class="metric-large">${deal.irr_pct}%</div>
                <div class="metric-label">Projected</div>
            </div>
            <div class="metric-card">
                <h4>Equity Multiple</h4>
                <div class="metric-large">${deal.equity_multiple}x</div>
                <div class="metric-label">Target</div>
            </div>
            <div class="metric-card">
                <h4>Market Class</h4>
                <div class="metric-large" style="font-size: 16px;">${deal.market_cluster || 'N/A'}</div>
                <div class="metric-label">Classification</div>
            </div>
        </div>

        <div class="visual-card">
            <h3>Deal Overview</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Deal ID</span>
                    <span class="value">#${deal.deal_id}</span>
                </li>
                <li>
                    <span class="label">Property Type</span>
                    <span class="value">${deal.property_type}</span>
                </li>
                <li>
                    <span class="label">Strategy</span>
                    <span class="value">${deal.strategy}</span>
                </li>
                <li>
                    <span class="label">Market</span>
                    <span class="value">${deal.market_name}</span>
                </li>
                <li>
                    <span class="label">Region</span>
                    <span class="value">${deal.region}</span>
                </li>
                <li>
                    <span class="label">Market Cluster</span>
                    <span class="value">${deal.market_cluster}</span>
                </li>
            </ul>
        </div>

        <div class="visual-card">
            <h3>Financial Metrics</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Purchase Price</span>
                    <span class="value">$${(deal.purchase_price / 1000000).toFixed(1)}M</span>
                </li>
                <li>
                    <span class="label">IRR</span>
                    <span class="value">${deal.irr_pct}%</span>
                </li>
                <li>
                    <span class="label">Equity Multiple</span>
                    <span class="value">${deal.equity_multiple}x</span>
                </li>
                <li>
                    <span class="label">Cap Rate</span>
                    <span class="value">${deal.cap_rate_pct}%</span>
                </li>
                <li>
                    <span class="label">ML Deal Score</span>
                    <span class="value">${deal.score_value}/100</span>
                </li>
            </ul>
        </div>

        <div class="visual-card">
            <h3>Market Fundamentals</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Rent Growth</span>
                    <span class="value">${deal.rent_growth_pct}%</span>
                </li>
                <li>
                    <span class="label">Population Growth</span>
                    <span class="value">${deal.population_growth_pct}%</span>
                </li>
                <li>
                    <span class="label">Employment Growth</span>
                    <span class="value">${deal.employment_growth_pct}%</span>
                </li>
                <li>
                    <span class="label">Market Cluster Score</span>
                    <span class="value">${deal.cluster_score}/100</span>
                </li>
            </ul>
        </div>

        <div class="visual-card">
            <h3>Investment Thesis</h3>
            <p style="line-height: 1.7; color: #6D4C41; font-size: 13px;">
                This <b>${deal.property_type}</b> investment represents a compelling <b>${deal.strategy}</b> 
                opportunity in <b>${deal.market_name}</b> (${deal.region} region). The deal is located in a 
                <b>${deal.market_cluster}</b> market with strong fundamentals including <b>${deal.rent_growth_pct}%</b> 
                rent growth and <b>${deal.population_growth_pct}%</b> population growth.
                <br><br>
                With a projected IRR of <b>${deal.irr_pct}%</b> and equity multiple of <b>${deal.equity_multiple}x</b>, 
                the deal offers attractive risk-adjusted returns. The ML model assigned a score of 
                <b>${deal.score_value}/100</b>, indicating 
                ${deal.score_value >= 85 ? 'exceptional' : deal.score_value >= 70 ? 'strong' : 'solid'} 
                investment merit based on market dynamics, financial projections, and comparable transaction analysis.
            </p>
        </div>
    `;
}

function selectLP(index) {
    if (!window.lpData || !window.lpData[index]) {
        console.error('LP data not found at index:', index);
        return;
    }
    
    const lp = window.lpData[index];
    const dealId = window.currentDealIdForLP;
    console.log('Selected LP:', lp);
    
    // Handle both simple LP queries and matched LP results
    const hasMatchData = lp.composite_score !== undefined;
    const compositeScore = hasMatchData ? lp.composite_score : (lp.similarity_score ? lp.similarity_score * 100 : 0);
    const vectorSimilarity = hasMatchData ? lp.vector_similarity : (lp.similarity_score ? lp.similarity_score * 100 : 0);
    const mlFitScore = lp.ml_fit_score || 0;
    const aumMillions = lp.aum_millions || (lp.preferences ? lp.preferences.aum_millions : 0);
    const strategyPref = lp.strategy_preference || (lp.preferences ? lp.preferences.strategy : 'N/A');
    const geographyPref = lp.geography_preference || (lp.preferences ? lp.preferences.geography : 'N/A');
    const sectorPref = lp.sector_preference || (lp.preferences ? lp.preferences.sector : 'N/A');
    const avgCommitment = lp.avg_commitment_size || (lp.preferences ? lp.preferences.avg_commitment_size : 0);
    const totalCommitments = lp.total_commitments || 0;
    
    // Format AUM display
    const aumDisplay = aumMillions > 0 ? `$${aumMillions}M` : 'N/A';
    const avgCommitmentDisplay = avgCommitment > 0 ? `$${avgCommitment}M` : 'N/A';
    
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-header">
            <h2>🤝 ${lp.lp_name}</h2>
            <p>${lp.lp_type}</p>
        </div>

        <div class="metric-grid">
            <div class="metric-card">
                <h4>${hasMatchData ? 'Match Score' : 'Similarity'}</h4>
                <div class="metric-large">${Math.round(compositeScore)}</div>
                <div class="metric-label">Out of 100</div>
            </div>
            <div class="metric-card">
                <h4>Vector Match</h4>
                <div class="metric-large">${vectorSimilarity.toFixed(1)}%</div>
                <div class="metric-label">AI Similarity</div>
            </div>
            <div class="metric-card">
                <h4>${hasMatchData ? 'ML Fit' : 'Commitments'}</h4>
                <div class="metric-large">${hasMatchData ? Math.round(mlFitScore) : totalCommitments}</div>
                <div class="metric-label">${hasMatchData ? 'Out of 100' : 'Total'}</div>
            </div>
            <div class="metric-card">
                <h4>AUM</h4>
                <div class="metric-large" style="font-size: ${aumMillions > 0 ? '28px' : '24px'};">${aumDisplay}</div>
                <div class="metric-label">Assets</div>
            </div>
        </div>

        <div class="visual-card">
            <h3>LP Profile</h3>
            <ul class="info-list">
                <li>
                    <span class="label">LP ID</span>
                    <span class="value">#${lp.lp_id}</span>
                </li>
                <li>
                    <span class="label">LP Name</span>
                    <span class="value">${lp.lp_name}</span>
                </li>
                <li>
                    <span class="label">LP Type</span>
                    <span class="value">${lp.lp_type}</span>
                </li>
                <li>
                    <span class="label">Assets Under Management</span>
                    <span class="value">${aumDisplay}</span>
                </li>
                <li>
                    <span class="label">Total Commitments</span>
                    <span class="value">${totalCommitments}</span>
                </li>
                <li>
                    <span class="label">Avg Commitment Size</span>
                    <span class="value">${avgCommitmentDisplay}</span>
                </li>
            </ul>
        </div>

        <div class="visual-card">
            <h3>Investment Preferences</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Strategy Preference</span>
                    <span class="value">${strategyPref}</span>
                </li>
                <li>
                    <span class="label">Geography Preference</span>
                    <span class="value">${geographyPref}</span>
                </li>
                <li>
                    <span class="label">Sector Preference</span>
                    <span class="value">${sectorPref}</span>
                </li>
                ${hasMatchData ? `
                <li>
                    <span class="label">Vector Similarity</span>
                    <span class="value">${vectorSimilarity.toFixed(1)}%</span>
                </li>
                <li>
                    <span class="label">ML Fit Score</span>
                    <span class="value">${Math.round(mlFitScore)}/100</span>
                </li>
                <li>
                    <span class="label">Composite Score</span>
                    <span class="value">${Math.round(compositeScore)}/100</span>
                </li>
                ` : ''}
            </ul>
        </div>

        ${lp.match_explanation ? `
        <div class="visual-card">
            <h3>Match Analysis</h3>
            <div style="line-height: 1.8; color: #6D4C41; font-size: 13px;">
                ${formatMatchExplanation(lp.match_explanation)}
            </div>
        </div>
        ` : ''}

        ${lp.talking_points ? `
        <div class="visual-card">
            <h3>Outreach Strategy</h3>
            <div style="line-height: 1.8; color: #6D4C41; font-size: 13px;">
                ${formatTalkingPoints(lp.talking_points)}
            </div>
        </div>
        ` : ''}

        ${!hasMatchData ? `
        <div class="visual-card">
            <h3>LP Overview</h3>
            <p style="line-height: 1.7; color: #6D4C41; font-size: 13px;">
                <b>${lp.lp_name}</b> is a <b>${lp.lp_type}</b>${aumMillions > 0 ? ` with <b>$${aumMillions}M</b> in assets under management` : ''}. 
                ${totalCommitments > 0 ? `The LP has made <b>${totalCommitments}</b> total commitments` : 'Investment history is being compiled'}${avgCommitment > 0 ? ` with an average commitment size of <b>$${avgCommitment}M</b>` : ''}. 
                Their investment preferences focus on <b>${strategyPref}</b> strategies in 
                <b>${geographyPref}</b> markets, with a particular interest in the <b>${sectorPref}</b> sector.
            </p>
        </div>
        ` : ''}
    `;
}

// Helper function to format match explanation
function formatMatchExplanation(text) {
    if (!text) return '';
    
    // Replace **bold** markdown with HTML bold
    let formatted = text.replace(/\*\*(.*?)\*\*/g, '<b>$1</b>');
    
    // Add line breaks for better readability
    formatted = formatted.replace(/\.\s+/g, '.<br><br>');
    
    return formatted;
}

// Helper function to format talking points
function formatTalkingPoints(text) {
    if (!text) return '';
    
    // Replace numbered lists with styled divs
    let formatted = text.replace(/(\d+)\.\s+\*\*(.*?)\*\*:\s+(.*?)(?=\d+\.|$)/gs, 
        '<div style="margin-bottom: 16px;"><div style="color: #D84315; font-weight: 600; margin-bottom: 6px;">$1. $2</div><div style="padding-left: 20px; color: #6D4C41;">$3</div></div>'
    );
    
    // If no numbered list detected, just format bold text
    if (formatted === text) {
        formatted = text.replace(/\*\*(.*?)\*\*/g, '<b style="color: #D84315;">$1</b>');
        formatted = formatted.replace(/\n/g, '<br>');
    }
    
    return formatted;
}

function selectInteraction(index) {
    if (!window.interactionData || !window.interactionData[index]) {
        console.error('Interaction data not found at index:', index);
        return;
    }
    
    const interaction = window.interactionData[index];
    console.log('Selected interaction:', interaction);
    
    const sentimentColor = interaction.sentiment === 'Positive' ? '#5D8B5F' : 
                          interaction.sentiment === 'Negative' ? '#B87A7A' : '#8A7565';
    
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-header">
            <h2>📧 ${interaction.lp_name}</h2>
            <p>${interaction.interaction_type} - ${interaction.interaction_date}</p>
        </div>

        <div class="metric-grid">
            <div class="metric-card">
                <h4>Sentiment</h4>
                <div class="metric-large" style="color: ${sentimentColor}; font-size: 24px;">${interaction.sentiment}</div>
                <div class="metric-label">Overall Tone</div>
            </div>
            <div class="metric-card">
                <h4>Type</h4>
                <div class="metric-large" style="font-size: 20px;">${interaction.interaction_type}</div>
                <div class="metric-label">Communication</div>
            </div>
            <div class="metric-card">
                <h4>LP ID</h4>
                <div class="metric-large">${interaction.lp_id}</div>
                <div class="metric-label">Investor</div>
            </div>
            <div class="metric-card">
                <h4>Date</h4>
                <div class="metric-large" style="font-size: 18px;">${interaction.interaction_date}</div>
                <div class="metric-label">When</div>
            </div>
        </div>

        <div class="visual-card">
            <h3>Interaction Details</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Subject</span>
                    <span class="value">${interaction.subject}</span>
                </li>
                <li>
                    <span class="label">Key Topics</span>
                    <span class="value">${interaction.key_topics}</span>
                </li>
                <li>
                    <span class="label">Sentiment</span>
                    <span class="value" style="color: ${sentimentColor};">${interaction.sentiment}</span>
                </li>
            </ul>
        </div>
    `;
}
function selectNews(index) 
{
    if (!window.newsData || !window.newsData[index]) {
        console.error('News data not found at index:', index);
        return;
    }
    
    const news = window.newsData[index];
    console.log('Selected news:', news);
    
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-header">
            <h2>📰 ${news.headline}</h2>
            <p>${news.source} - ${news.publish_date}</p>
        </div>

        <div class="metric-grid">
            <div class="metric-card">
                <h4>Source</h4>
                <div class="metric-large" style="font-size: 18px;">${news.source}</div>
                <div class="metric-label">Publication</div>
            </div>
            <div class="metric-card">
                <h4>Date</h4>
                <div class="metric-large" style="font-size: 18px;">${news.publish_date}</div>
                <div class="metric-label">Published</div>
            </div>
            <div class="metric-card">
                <h4>Sectors</h4>
                <div class="metric-large" style="font-size: 16px;">${news.relevant_sectors}</div>
                <div class="metric-label">Relevant To</div>
            </div>
            <div class="metric-card">
                <h4>Strategies</h4>
                <div class="metric-large" style="font-size: 16px;">${news.relevant_strategies}</div>
                <div class="metric-label">Impact</div>
            </div>
        </div>

        <div class="visual-card">
            <h3>Article Overview</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Headline</span>
                    <span class="value">${news.headline}</span>
                </li>
                <li>
                    <span class="label">Source</span>
                    <span class="value">${news.source}</span>
                </li>
                <li>
                    <span class="label">Relevant Sectors</span>
                    <span class="value">${news.relevant_sectors}</span>
                </li>
            </ul>
        </div>
    `;
}
function selectMarket(index) {
    if (!window.marketData || !window.marketData[index]) {
        console.error('Market data not found at index:', index);
        return;
    }
    
    const market = window.marketData[index];
    console.log('Selected market:', market);
    
    const panel = document.getElementById('dashboardPanel');
    panel.innerHTML = `
        <div class="dashboard-header">
            <h2>🗺️ ${market.market_name}</h2>
            <p>${market.market_cluster} Market | ${market.region} Region</p>
        </div>

        <div class="metric-grid">
            <div class="metric-card">
                <h4>ML Score</h4>
                <div class="metric-large">${market.avg_score}</div>
                <div class="metric-label">Average</div>
            </div>
            <div class="metric-card">
                <h4>Deals</h4>
                <div class="metric-large">${market.deal_count}</div>
                <div class="metric-label">Available</div>
            </div>
            <div class="metric-card">
                <h4>Avg IRR</h4>
                <div class="metric-large">${market.avg_irr_pct}%</div>
                <div class="metric-label">Average</div>
            </div>
            <div class="metric-card">
                <h4>Top IRR</h4>
                <div class="metric-large">${market.top_deal_irr}%</div>
                <div class="metric-label">Best Deal</div>
            </div>
        </div>

        <div class="visual-card">
            <h3>Market Overview</h3>
            <ul class="info-list">
                <li>
                    <span class="label">Region</span>
                    <span class="value">${market.region}</span>
                </li>
                <li>
                    <span class="label">Classification</span>
                    <span class="value">${market.market_cluster}</span>
                </li>
                <li>
                    <span class="label">Property Types</span>
                    <span class="value">${market.property_types.join(', ')}</span>
                </li>
                <li>
                    <span class="label">Deal Count</span>
                    <span class="value">${market.deal_count}</span>
                </li>
            </ul>
        </div>

        <div class="visual-card">
            <h3>Market Analysis</h3>
            <p style="line-height: 1.7; color: #6D4C41; font-size: 13px;">
                <b>${market.market_name}</b> is a <b>${market.market_cluster}</b> market in the <b>${market.region}</b> region 
                with <b>${market.deal_count}</b> available deals. The average IRR is <b>${market.avg_irr_pct}%</b>, 
                with the top deal achieving <b>${market.top_deal_irr}%</b>. The ML analysis assigned an average score of 
                <b>${market.avg_score}/100</b>, indicating strong investment potential.
            </p>
        </div>
    `;
}
// ============================================================================
// DOWNLOAD FUNCTIONS
// ============================================================================

function downloadMemo() {
    if (!lastGeneratedMemo) return alert('No memo available');
    try {
        const byteCharacters = atob(lastGeneratedMemo.data);
        const byteArray = new Uint8Array(byteCharacters.length);
        for (let i = 0; i < byteCharacters.length; i++) {
            byteArray[i] = byteCharacters.charCodeAt(i);
        }
        const blob = new Blob([byteArray], { type: 'application/pdf' });
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = lastGeneratedMemo.filename;
        link.click();
        addAIMessage('✅ Memo download started!');
    } catch (error) {
        alert('Download failed: ' + error.message);
    }
}

function downloadPPT() {
    if (!lastGeneratedPPT) return alert('No presentation available');
    try {
        const byteCharacters = atob(lastGeneratedPPT.data);
        const byteArray = new Uint8Array(byteCharacters.length);
        for (let i = 0; i < byteCharacters.length; i++) {
            byteArray[i] = byteCharacters.charCodeAt(i);
        }
        const blob = new Blob([byteArray], { type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation' });
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = lastGeneratedPPT.filename;
        link.click();
        addAIMessage('✅ Presentation download started!');
    } catch (error) {
        alert('Download failed: ' + error.message);
    }
}

// ============================================================================
// UTILITY FUNCTIONS
// ============================================================================

function showLoading(text = 'Processing...') {
    document.getElementById('loadingText').textContent = text;
    document.getElementById('loadingOverlay').classList.add('active');
}

function hideLoading() {
    document.getElementById('loadingOverlay').classList.remove('active');
}