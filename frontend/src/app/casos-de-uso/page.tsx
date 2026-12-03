import UseCasesProfiles from '@/components/UseCasesProfiles'
import Link from 'next/link'

export default function CasosDeUsoPage() {
  return (
    <main className="min-h-screen bg-[#fafaf8]">
      <div className="fixed top-4 left-4 z-50">
        <Link 
          href="/" 
          className="text-[#1a1a2e] hover:bg-white flex items-center gap-2 text-sm font-medium transition-colors bg-[#fafaf8] hover:shadow-md px-4 py-2.5 rounded-full border border-gray-200 shadow-sm backdrop-blur-sm"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M19 12H5M12 19l-7-7 7-7"/>
          </svg>
          Página Inicial
        </Link>
      </div>
      <UseCasesProfiles />
    </main>
  )
}
