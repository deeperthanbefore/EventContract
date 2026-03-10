import { useNavigate } from 'react-router-dom';

export default function DashboardHeader() {
  const navigate = useNavigate();

  return (
    <header className="sticky top-0 z-50 bg-slate-900/80 backdrop-blur-xl border-b border-white/10 shadow-2xl">
      <div className="container mx-auto px-4 py-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            {/* 返回按钮 */}
            <button
              onClick={() => navigate('/')}
              className="p-2 hover:bg-slate-800/50 rounded-lg transition-all group"
              aria-label="返回主页"
            >
              <svg className="w-5 h-5 text-slate-400 group-hover:text-indigo-400 transition-colors" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
              </svg>
            </button>
            
            <h1 className="text-xl md:text-2xl font-bold bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent">
              ⚡ instantContract
            </h1>
          </div>
        </div>
      </div>
    </header>
  );
}
