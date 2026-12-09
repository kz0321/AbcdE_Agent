---
name: agno-agent-ui
description: Design or revise conversational agent workspaces using Agno Agent UI patterns for navigation, the message stream, a persistent composer, tool progress and references. Use for interactive chat products.
---

# Agno Agent UI patterns

Read the [pinned upstream tree](https://github.com/agno-agi/agent-ui/tree/6dad9593fca6756e1813e4f4b3b2620be6377691/src/components/chat) for the component that matches the task.

- Sidebar/Sidebar.tsx and Sidebar/Sessions show how workspace controls and conversations fit in narrow navigation. Persist sensitive conversations only if the product explicitly needs it.
- ChatArea/ChatArea.tsx separates MessageArea from the sticky ChatInput. Keep long responses scrollable and the primary control reachable.
- ChatArea/Messages/ChatBlankState.tsx offers a deliberate empty state. Make starters perform an actual input action. In active sessions differentiate user and assistant turns and keep source references near the claims they support.
- ChatArea/ScrollToBottom.tsx covers returning to the newest response. Preserve the reading position when someone scrolls back.
- Map existing backend lifecycle events to visible states. Show an explicit failure or cancellation, and never imply token streaming or AgentOS integration if the backend only polls.

Reuse the host's framework if it can implement these interactions. For a real AgentOS connection consult the upstream README for the supported API generation. Exercise empty, pending, cited answer, follow-up and error states with keyboard input and narrow and wide viewports.
