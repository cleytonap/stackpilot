export type MessageRole = 'user' | 'assistant' | 'system'

export interface ChatMessage {
  id: number
  role: MessageRole
  content: string
  created_at: string
}

export interface ChatMessageCreate {
  content: string
}

export interface ChatResponse {
  user_message: ChatMessage
  assistant_message: ChatMessage
}

export interface ChatHistoryResponse {
  messages: ChatMessage[]
  total: number
}
