'use client'

interface PhoneMockupProps {
  children: React.ReactNode
  className?: string
}

export default function PhoneMockup({ children, className = '' }: PhoneMockupProps) {
  return (
    <div className={`relative mx-auto ${className}`}>
      {/* Phone outer shell */}
      <div className="relative bg-[#1a1a1a] rounded-[3rem] p-[3px] shadow-[0_25px_60px_rgba(0,0,0,0.5)]">
        {/* Phone inner bezel */}
        <div className="relative bg-[#000] rounded-[2.8rem] overflow-hidden">

          {/* Status bar — dark on light WhatsApp */}
          <div className="relative bg-[#075E54] px-6 pt-3 pb-0 flex justify-between items-center">
            <span className="text-white text-[11px] font-semibold">9:41</span>
            {/* Dynamic Island */}
            <div className="absolute top-2 left-1/2 -translate-x-1/2 w-[90px] h-[25px] bg-black rounded-full" />
            <div className="flex items-center gap-1">
              <svg width="15" height="11" viewBox="0 0 15 11" fill="white">
                <rect x="0" y="7" width="3" height="4" rx="0.5" opacity="0.4"/>
                <rect x="4" y="5" width="3" height="6" rx="0.5" opacity="0.6"/>
                <rect x="8" y="2" width="3" height="9" rx="0.5" opacity="0.8"/>
                <rect x="12" y="0" width="3" height="11" rx="0.5"/>
              </svg>
              <svg width="13" height="10" viewBox="0 0 16 12" fill="white" className="ml-0.5">
                <path d="M8 9.5a1.5 1.5 0 110 3 1.5 1.5 0 010-3z"/>
                <path d="M4.93 7.78a4.57 4.57 0 016.14 0" fill="none" stroke="white" strokeWidth="1.5" strokeLinecap="round"/>
                <path d="M2.1 4.95a8.14 8.14 0 0111.8 0" fill="none" stroke="white" strokeWidth="1.5" strokeLinecap="round"/>
              </svg>
              <svg width="22" height="11" viewBox="0 0 25 12" className="ml-0.5">
                <rect x="0" y="0.5" width="21" height="11" rx="2.5" stroke="white" strokeWidth="1" fill="none"/>
                <rect x="22" y="3.5" width="2" height="5" rx="1" fill="white" opacity="0.4"/>
                <rect x="1.5" y="2" width="18" height="8" rx="1.5" fill="#4ade80"/>
              </svg>
            </div>
          </div>

          {/* WhatsApp header bar — green */}
          <div className="bg-[#075E54] px-3 pb-2.5 pt-1.5 flex items-center gap-2">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="15 18 9 12 15 6"/>
            </svg>
            <div className="w-[34px] h-[34px] rounded-full bg-[#1a1a2e] flex items-center justify-center flex-shrink-0">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-white text-[15px] font-medium leading-tight truncate">StackPilot</p>
              <p className="text-[#b0d9c7] text-[12px] leading-tight">online</p>
            </div>
            <div className="flex items-center gap-4">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8">
                <path d="M15.6 11.7c.7-.4 1.5.1 1.5.9v3c0 .8-.8 1.3-1.5.9L13 15V9l2.6-1.5z"/>
                <rect x="2" y="6" width="11" height="12" rx="2" stroke="white" strokeWidth="1.8" fill="none"/>
              </svg>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8">
                <path d="M22 16.92v3a2 2 0 01-2.18 2 19.79 19.79 0 01-8.63-3.07 19.5 19.5 0 01-6-6 19.79 19.79 0 01-3.07-8.67A2 2 0 014.11 2h3a2 2 0 012 1.72 12.84 12.84 0 00.7 2.81 2 2 0 01-.45 2.11L8.09 9.91a16 16 0 006 6l1.27-1.27a2 2 0 012.11-.45 12.84 12.84 0 002.81.7A2 2 0 0122 16.92z"/>
              </svg>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="white">
                <circle cx="12" cy="5" r="1.5"/>
                <circle cx="12" cy="12" r="1.5"/>
                <circle cx="12" cy="19" r="1.5"/>
              </svg>
            </div>
          </div>

          {/* Chat area — WhatsApp light theme with doodle wallpaper */}
          <div
            className="relative h-[320px] sm:h-[340px] px-2 py-3 space-y-2 wa-chat-bg overflow-y-auto" style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
          >
            {children}
          </div>

          {/* Input bar — light theme */}
          <div className="bg-[#f0f0f0] px-[6px] py-[5px] flex items-end gap-[6px]">
            <div className="flex-1 bg-white rounded-[21px] px-2 py-[6px] flex items-center gap-1.5 min-h-[36px] border border-gray-200">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" stroke="#8696a0" strokeWidth="1.5"/>
                <path d="M8 14s1.5 2 4 2 4-2 4-2" stroke="#8696a0" strokeWidth="1.5" strokeLinecap="round"/>
                <circle cx="9" cy="9.5" r="1.2" fill="#8696a0"/>
                <circle cx="15" cy="9.5" r="1.2" fill="#8696a0"/>
              </svg>
              <span className="text-[#8696a0] text-[15px] flex-1">Mensagem</span>
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="#8696a0" strokeWidth="1.5" strokeLinecap="round" className="rotate-45">
                <path d="M21.44 11.05l-9.19 9.19a6 6 0 01-8.49-8.49l9.19-9.19a4 4 0 015.66 5.66l-9.2 9.19a2 2 0 01-2.83-2.83l8.49-8.48"/>
              </svg>
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="#8696a0" strokeWidth="1.5" className="ml-0.5">
                <path d="M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2z"/>
                <circle cx="12" cy="13" r="4"/>
              </svg>
            </div>
            <div className="w-[40px] h-[40px] bg-[#00a884] rounded-full flex items-center justify-center flex-shrink-0">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="white">
                <path d="M12 1a4 4 0 00-4 4v7a4 4 0 008 0V5a4 4 0 00-4-4z"/>
                <path d="M19 10v2a7 7 0 01-14 0v-2" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round"/>
                <line x1="12" y1="19" x2="12" y2="22" stroke="white" strokeWidth="2" strokeLinecap="round"/>
              </svg>
            </div>
          </div>

          {/* Home indicator */}
          <div className="bg-[#f0f0f0] flex justify-center py-2">
            <div className="w-[120px] h-[4px] bg-black/15 rounded-full" />
          </div>
        </div>
      </div>
    </div>
  )
}

interface ChatBubbleProps {
  message: string
  isUser?: boolean
  time?: string
}

export function ChatBubble({ message, isUser = false, time = '' }: ChatBubbleProps) {
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} mb-[2px]`}>
      <div
        className={`relative max-w-[82%] px-[9px] pt-[6px] pb-[7px] shadow-[0_1px_1px_rgba(0,0,0,0.08)] ${
          isUser
            ? 'bg-[#DCF8C6] rounded-[7.5px] rounded-tr-none ml-[12px]'
            : 'bg-white rounded-[7.5px] rounded-tl-none mr-[12px]'
        }`}
      >
        {/* SVG tail */}
        {isUser ? (
          <svg className="absolute -right-[8px] top-0" width="9" height="14" viewBox="0 0 9 14">
            <path d="M0 0h1c0 3.3 2.1 6 5 8l3 2V0" fill="#DCF8C6"/>
          </svg>
        ) : (
          <svg className="absolute -left-[8px] top-0" width="9" height="14" viewBox="0 0 9 14">
            <path d="M9 0H8c0 3.3-2.1 6-5 8L0 10V0" fill="white"/>
          </svg>
        )}

        {/* Message text */}
        <p className="text-[#303030] text-[14.2px] leading-[19px] whitespace-pre-line text-left">{message}</p>

        {/* Timestamp + checkmarks */}
        {time && (
          <div className="flex items-center justify-end gap-[3px] -mb-[2px] mt-[2px]">
            <span className="text-[11px] text-[#667781] leading-none">{time}</span>
            {isUser && (
              <svg width="16" height="9" viewBox="0 0 16 11" className="ml-[1px]">
                <path d="M11.071.653a.457.457 0 00-.304-.102.493.493 0 00-.381.178l-6.19 7.636-2.011-2.095a.463.463 0 00-.336-.153.47.47 0 00-.343.144.519.519 0 00-.137.349.57.57 0 00 .158.364l2.357 2.461a.455.455 0 00.662.011l6.535-8.058a.493.493 0 00.117-.349.437.437 0 00-.127-.286z" fill="#53bdeb"/>
                <path d="M14.071.653a.457.457 0 00-.304-.102.493.493 0 00-.381.178l-6.19 7.636-2.011-2.095a.463.463 0 00-.336-.153.47.47 0 00-.343.144.519.519 0 00-.137.349.57.57 0 00 .158.364l2.357 2.461a.455.455 0 00.662.011l6.535-8.058a.493.493 0 00.117-.349.437.437 0 00-.127-.286z" fill="#53bdeb"/>
              </svg>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
