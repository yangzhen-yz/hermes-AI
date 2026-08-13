<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import TopNav from './components/TopNav.vue'
import Sidebar from './components/Sidebar.vue'
import ChatArea from './components/ChatArea.vue'
import AgentPanel from './components/AgentPanel.vue'
import AddAgentModal from './components/AddAgentModal.vue'
import Login from './components/Login.vue'
import SkillsView from './components/SkillsView.vue'
import AutomationsView from './components/AutomationsView.vue'
import AgentExploreView from './components/AgentExploreView.vue'
import ModelsView from './components/ModelsView.vue'
import {
  store,
  checkAuth,
  loadConfig,
  loadModels,
  loadConversations,
  loadConversation,
  createNewConversation,
  loadAgents,
  selectAgent,
} from './store'

const activeTab = ref('chat')
const showAddAgent = ref(false)

onMounted(async () => {
  await checkAuth()
  if (store.user) {
    loadConfig()
    loadModels()
    loadConversations()
    loadAgents()
  }
  window.addEventListener('open-chat-with-prompt', onOpenChatWithPrompt)
})

onUnmounted(() => {
  window.removeEventListener('open-chat-with-prompt', onOpenChatWithPrompt)
})

/** Re-initialize the app after a successful login. */
function onLoggedIn() {
  loadConfig()
  loadModels()
  loadConversations()
  loadAgents()
}

/** Create a brand-new conversation and select it. */
async function handleNewConversation() {
  store.activeNav = 'conversations'
  const conv = await createNewConversation()
  if (conv) {
    store.activeConversation = {
      id: conv.id,
      title: conv.title || '新对话',
      messages: [],
      agent_id: conv.agent_id || null,
    }
    store.activeConversationId = conv.id
  } else {
    // Backend unavailable: fall back to lazy mode (welcome screen).
    store.activeConversation = null
    store.activeConversationId = null
  }
}

/** Select an existing conversation from the sidebar. */
async function handleSelectConversation(id) {
  store.activeNav = 'conversations'
  await loadConversation(id)
}

/** Sidebar navigation: switch the main view (skills / automations / etc). */
function handleNavigate(key) {
  store.activeNav = key
  if (key === 'conversations') {
    // Re-show the chat area (no separate component needed, ChatArea handles empty state)
  }
}

/** Listener: a child view asked to open a chat with a pre-filled prompt. */
function onOpenChatWithPrompt(e) {
  const prompt = e.detail
  store.activeNav = 'conversations'
  handleNewConversation().then(() => {
    store.pendingPrompt = prompt
  })
}

function handleSwitchTab(key) {
  activeTab.value = key
  // Chat and Agents are mutually exclusive tabs; sync the panel state.
  store.showAgentPanel = key === 'agents'
}

function handleAgentCreated(agent) {
  // Auto-select the newly created agent for new conversations.
  selectAgent(agent)
}

function handleSelectAgent(agent) {
  selectAgent(agent)
}
</script>

<template>
  <Login v-if="!store.user" @logged-in="onLoggedIn" />
  <div v-else class="flex h-screen w-screen flex-col overflow-hidden bg-canvas">
    <TopNav :active-tab="activeTab" @switch-tab="handleSwitchTab" />
    <div class="flex min-h-0 flex-1">
      <Sidebar
        @new-conversation="handleNewConversation"
        @select="handleSelectConversation"
        @navigate="handleNavigate"
      />
      <!-- Main content area switches by activeNav -->
      <SkillsView v-if="store.activeNav === 'skills'" />
      <AutomationsView v-else-if="store.activeNav === 'automations'" />
      <AgentExploreView v-else-if="store.activeNav === 'explore'" />
      <ModelsView v-else-if="store.activeNav === 'models'" />
      <ChatArea v-else />
      <AgentPanel
        v-if="store.showAgentPanel"
        @add-agent="showAddAgent = true"
        @select-agent="handleSelectAgent"
      />
    </div>

    <!-- Add agent modal -->
    <AddAgentModal
      v-if="showAddAgent"
      @close="showAddAgent = false"
      @created="handleAgentCreated"
    />
  </div>
</template>
