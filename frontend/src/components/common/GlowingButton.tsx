import type { ReactNode, ButtonHTMLAttributes } from 'react';

interface GlowingButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: 'primary' | 'secondary' | 'success';
  glowColor?: string;
}

export default function GlowingButton({ 
  children, 
  variant = 'primary',
  glowColor,
  className = '',
  ...props 
}: GlowingButtonProps) {
  const variants = {
    primary: 'bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-700 hover:to-purple-700 shadow-indigo-500/50',
    secondary: 'bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 shadow-blue-500/50',
    success: 'bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 shadow-emerald-500/50',
  };

  return (
    <button
      className={`
        relative px-6 py-3 rounded-xl font-semibold text-white
        ${variants[variant]}
        shadow-lg hover:shadow-xl
        transform hover:scale-105 active:scale-95
        transition-all duration-300
        disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none
        ${className}
      `}
      {...props}
    >
      <span className="relative z-10">{children}</span>
      <div className="absolute inset-0 rounded-xl bg-gradient-to-r from-white/0 via-white/20 to-white/0 opacity-0 hover:opacity-100 transition-opacity duration-300" />
    </button>
  );
}
