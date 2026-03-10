import React from 'react';
import { Link } from 'react-router-dom';

const Footer: React.FC = () => {
  const currentYear = new Date().getFullYear();

  return (
    <footer className="bg-gray-50 border-t border-gray-200 mt-auto">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {/* 平台信息 */}
          <div>
            <h3 className="text-lg font-bold text-gray-900 mb-3">instantContract</h3>
            <p className="text-sm text-gray-600">
              Web3 去中心化交易平台，提供即时合约的交易服务。
            </p>
          </div>

          {/* 快速链接 */}
          <div>
            <h4 className="text-sm font-semibold text-gray-900 mb-3">快速链接</h4>
            <ul className="space-y-2">
              <li>
                <Link to="/" className="text-sm text-gray-600 hover:text-blue-600 transition-colors">
                  首页
                </Link>
              </li>
              <li>
                <Link to="/login" className="text-sm text-gray-600 hover:text-blue-600 transition-colors">
                  连接钱包
                </Link>
              </li>
            </ul>
          </div>

          {/* 联系方式 */}
          <div>
            <h4 className="text-sm font-semibold text-gray-900 mb-3">联系我们</h4>
            <ul className="space-y-2">
              <li className="text-sm text-gray-600">
                邮箱: support@instantcontract.com
              </li>
              <li className="text-sm text-gray-600">
                社区: Discord / Telegram
              </li>
            </ul>
          </div>
        </div>

        {/* 版权信息 */}
        <div className="mt-8 pt-8 border-t border-gray-200">
          <p className="text-center text-sm text-gray-500">
            © {currentYear} instantContract. 保留所有权利。
          </p>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
