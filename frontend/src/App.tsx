import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useWallet } from './hooks/useWallet';
import { AdminProvider } from './contexts/AdminContext';
import { useAdmin } from './hooks/useAdmin';
import HomePage from './pages/HomePage';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import InstantContractPage from './pages/InstantContractPage';
import MarketPage from './pages/MarketPage';
import AssetsPage from './pages/AssetsPage';
import TradePage from './pages/TradePage';
import AdminLoginPage from './pages/admin/AdminLoginPage';
import PriceTargetManagementPage from './pages/admin/PriceTargetManagementPage';
import SlippageConfigManagementPage from './pages/admin/SlippageConfigManagementPage';
import OverviewManagementPage from './pages/admin/OverviewManagementPage';
import DataDictionaryManagementPage from './pages/admin/DataDictionaryManagementPage';
import MessageManagementPage from './pages/admin/MessageManagementPage';
import AIPredictionConfigsManagementPage from './pages/admin/AIPredictionConfigsManagementPage';
import RechargeRecordManagementPage from './pages/admin/RechargeRecordManagementPage';
import WithdrawRecordManagementPage from './pages/admin/WithdrawRecordManagementPage';
import FinancingProductManagementPage from './pages/admin/FinancingProductManagementPage';
import UserManagementPage from './pages/admin/UserManagementPage';
import UploadFileManagementPage from './pages/admin/UploadFileManagementPage';
import UserStatisticsManagementPage from './pages/admin/UserStatisticsManagementPage';
import ContractOrderManagementPage from './pages/admin/ContractOrderManagementPage';
import CoinInfoManagementPage from './pages/admin/CoinInfoManagementPage';
import BalanceLogManagementPage from './pages/admin/BalanceLogManagementPage';
import PowerParamsManagementPage from './pages/admin/PowerParamsManagementPage';
import PowerLevelParamsManagementPage from './pages/admin/PowerLevelParamsManagementPage';
import PowerReleaseParamsManagementPage from './pages/admin/PowerReleaseParamsManagementPage';
import TeamLevelParamsManagementPage from './pages/admin/TeamLevelParamsManagementPage';
import InvestmentRecordsManagementPage from './pages/admin/InvestmentRecordsManagementPage';
import UserPowerWalletManagementPage from './pages/admin/UserPowerWalletManagementPage';
import './App.css';

// 受保护的路由组件（主用户）
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isConnected } = useWallet();
  
  if (!isConnected) {
    return <Navigate to="/login" replace />;
  }
  
  return <>{children}</>;
}

// 管理员受保护的路由组件
function AdminProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAdmin();
  
  // 加载中显示空白或加载指示器
  if (isLoading) {
    return (
      <div className="min-h-screen bg-gray-900 flex items-center justify-center">
        <svg className="animate-spin h-8 w-8 text-indigo-500" fill="none" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
        </svg>
      </div>
    );
  }
  
  if (!isAuthenticated) {
    return <Navigate to="/admin/login" replace />;
  }
  
  return <>{children}</>;
}

// 管理员路由包装组件（包含 AdminProvider）
function AdminRoutes() {
  return (
    <AdminProvider>
      <Routes>
        <Route path="login" element={<AdminLoginPage />} />
        <Route 
          path="dashboard" 
          element={
            <AdminProtectedRoute>
              <Navigate to="/admin/overview" replace />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="overview" 
          element={
            <AdminProtectedRoute>
              <OverviewManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="price-targets" 
          element={
            <AdminProtectedRoute>
              <PriceTargetManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="slippage-configs" 
          element={
            <AdminProtectedRoute>
              <SlippageConfigManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="ai-prediction-configs" 
          element={
            <AdminProtectedRoute>
              <AIPredictionConfigsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="upload-files" 
          element={
            <AdminProtectedRoute>
              <UploadFileManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="messages" 
          element={
            <AdminProtectedRoute>
              <MessageManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="balance-logs" 
          element={
            <AdminProtectedRoute>
              <BalanceLogManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="recharge-records" 
          element={
            <AdminProtectedRoute>
              <RechargeRecordManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="withdraw-records" 
          element={
            <AdminProtectedRoute>
              <WithdrawRecordManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="coin-info" 
          element={
            <AdminProtectedRoute>
              <CoinInfoManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="positions" 
          element={
            <AdminProtectedRoute>
              <ContractOrderManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="financing-products" 
          element={
            <AdminProtectedRoute>
              <FinancingProductManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="users" 
          element={
            <AdminProtectedRoute>
              <UserManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="user-statistics" 
          element={
            <AdminProtectedRoute>
              <UserStatisticsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="data-dictionary" 
          element={
            <AdminProtectedRoute>
              <DataDictionaryManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="power-params" 
          element={
            <AdminProtectedRoute>
              <PowerParamsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="power-release-params" 
          element={
            <AdminProtectedRoute>
              <PowerReleaseParamsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="power-level-params" 
          element={
            <AdminProtectedRoute>
              <PowerLevelParamsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="team-level-params" 
          element={
            <AdminProtectedRoute>
              <TeamLevelParamsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="user-power-wallets" 
          element={
            <AdminProtectedRoute>
              <UserPowerWalletManagementPage />
            </AdminProtectedRoute>
          } 
        />
        <Route 
          path="investments" 
          element={
            <AdminProtectedRoute>
              <InvestmentRecordsManagementPage />
            </AdminProtectedRoute>
          } 
        />
        {/* 默认重定向到价格目标管理 */}
        <Route path="" element={<Navigate to="/admin/login" replace />} />
        <Route path="*" element={<Navigate to="/admin/login" replace />} />
      </Routes>
    </AdminProvider>
  );
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* 主用户路由 */}
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route 
          path="/dashboard" 
          element={
            <ProtectedRoute>
              <DashboardPage />
            </ProtectedRoute>
          } 
        />
        <Route 
          path="/instant-contract" 
          element={
            <ProtectedRoute>
              <InstantContractPage />
            </ProtectedRoute>
          } 
        />
        <Route 
          path="/market" 
          element={
            <ProtectedRoute>
              <MarketPage />
            </ProtectedRoute>
          } 
        />
        <Route 
          path="/assets" 
          element={
            <ProtectedRoute>
              <AssetsPage />
            </ProtectedRoute>
          } 
        />
        <Route 
          path="/trade" 
          element={
            <ProtectedRoute>
              <TradePage />
            </ProtectedRoute>
          } 
        />
        
        {/* 管理员路由 - 使用独立的 AdminProvider */}
        <Route path="/admin/*" element={<AdminRoutes />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
