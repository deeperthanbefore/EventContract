import type { ReactNode } from 'react';

interface Web3CardProps {
  title: string;
  icon: ReactNode;
  children: ReactNode;
  gradient?: string;
  className?: string;
}

export default function Web3Card({ 
  title, 
  icon, 
  children, 
  gradient = 'from-indigo-500 to-purple-600',
  className = '' 
}: Web3CardProps) {
  return (
    <div className={`bg-white rounded-2xl shadow-lg hover:shadow-xl transition-all duration-300 overflow-hidden ${className}`}>
      <div className={`bg-gradient-to-r ${gradient} p-6`}>
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-white/20 backdrop-blur-sm rounded-xl flex items-center justify-center">
            {icon}
          </div>
          <h3 className="text-xl font-bold text-white">{title}</h3>
        </div>
      </div>
      <div className="p-6">
        {children}
      </div>
    </div>
  );
}
