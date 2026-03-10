/**
 * 测试工具函数
 * 提供完整的应用环境用于集成测试
 */
import type { ReactElement } from 'react';
import { render, type RenderOptions } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { WalletProvider } from '../contexts/WalletContext';
import { PositionProvider } from '../contexts/PositionContext';

/**
 * 包含所有 Provider 的测试 Wrapper
 */
function AllTheProviders({ children }: { children: React.ReactNode }) {
  return (
    <BrowserRouter>
      <WalletProvider>
        <PositionProvider>
          {children}
        </PositionProvider>
      </WalletProvider>
    </BrowserRouter>
  );
}

/**
 * 自定义 render 函数，自动包含所有 Provider
 */
function customRender(
  ui: ReactElement,
  options?: Omit<RenderOptions, 'wrapper'>,
) {
  return render(ui, { wrapper: AllTheProviders, ...options });
}

export * from '@testing-library/react';
export { customRender as render };
