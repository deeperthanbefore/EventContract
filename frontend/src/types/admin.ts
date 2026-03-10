/**
 * 管理员相关类型定义
 * 用于后台管理系统的类型安全
 */

/**
 * 管理员信息
 */
export interface AdminInfo {
  id: number;
  wallet_address: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

/**
 * 管理员 Nonce 请求
 */
export interface AdminNonceRequest {
  wallet_address: string;
}

/**
 * 管理员 Nonce 响应
 */
export interface AdminNonceResponse {
  nonce: string;
  message: string;
}

/**
 * 管理员登录请求
 */
export interface AdminLoginRequest {
  wallet_address: string;
  signature: string;
  message: string;
}

/**
 * 管理员登录响应
 */
export interface AdminLoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  admin: AdminInfo;
}

/**
 * 管理员 Token 刷新响应
 */
export interface AdminTokenRefreshResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

/**
 * 价格目标信息
 */
export interface PriceTarget {
  id: number;
  symbol: string;
  target_time: string;
  target_price: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

/**
 * 创建价格目标请求
 */
export interface CreatePriceTargetRequest {
  symbol: string;
  target_time: string;
  target_price: string;
}

/**
 * 更新价格目标请求
 */
export interface UpdatePriceTargetRequest {
  target_time?: string;
  target_price?: string;
}

/**
 * 价格目标列表响应
 */
export interface PriceTargetListResponse {
  items: PriceTarget[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 算力参数项
 */
export interface PowerParamsItem {
  id: number;
  start_amount: string;
  end_amount: string;
  ratio: string;
  updated_at: string;
}

/**
 * 算力参数列表响应
 */
export interface PowerParamsListResponse {
  items: PowerParamsItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 算力释放参数项
 */
export interface PowerReleaseParamsItem {
  id: number;
  start_amount: string;
  end_amount: string;
  ratio: string;
  updated_at: string;
}

/**
 * 算力释放参数列表响应
 */
export interface PowerReleaseParamsListResponse {
  items: PowerReleaseParamsItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 价格目标查询参数
 */
export interface PriceTargetQueryParams {
  symbol?: string;
  is_active?: boolean;
  page?: number;
  limit?: number;
}

export interface PowerLevelParamsItem {
  id: number;
  level: number;
  requisite_one: string;
  requisite_two: string;
  requisite_three: string;
  reward_ratio: string;
  updated_at: string;
}

export interface PowerLevelParamsListResponse {
  items: PowerLevelParamsItem[];
  total: number;
  page: number;
  limit: number;
}

export interface TeamLevelParamsItem {
  id: number;
  level: number;
  requisite: string;
  reward_ratio: string;
  updated_at: string;
}

export interface TeamLevelParamsListResponse {
  items: TeamLevelParamsItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 管理员上下文状态
 */
export interface AdminState {
  admin: AdminInfo | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
}

/**
 * 滑点配置信息
 */
export interface SlippageConfig {
  id: number;
  type: number;
  level: number;
  min_amount: string;
  max_amount: string | null;
  slippage_ratio: string;
  additional_step_amount: string | null;
  additional_step_ratio: string | null;
  token_symbol: string;
  symbol_pattern: string;
  created_at: string;
  updated_at: string;
}

/**
 * 创建滑点配置请求
 */
export interface CreateSlippageConfigRequest {
  type: number;
  level: number;
  min_amount: string;
  max_amount: string | null;
  slippage_ratio: string;
  additional_step_amount: string | null;
  additional_step_ratio: string | null;
  token_symbol: string;
  symbol_pattern: string;
}

/**
 * 更新滑点配置请求
 */
export interface UpdateSlippageConfigRequest {
  type?: number;
  level?: number;
  min_amount?: string;
  max_amount?: string | null;
  slippage_ratio?: string;
  additional_step_amount?: string | null;
  additional_step_ratio?: string | null;
  token_symbol?: string;
  symbol_pattern?: string;
}

/**
 * 滑点配置列表响应
 */
export interface SlippageConfigListResponse {
  items: SlippageConfig[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 滑点配置查询参数
 */
export interface SlippageConfigQueryParams {
  type?: number;
  token_symbol?: string;
  symbol_pattern?: string;
  page?: number;
  limit?: number;
}

export interface AdminInvestmentItem {
  wallet_address: string;
  unilive_id: string | null;
  amount: string;
  usdt_quantity: string;
  token_quantity: string;
  power_ratio: string;
  power_value: string;
  hash: string | null;
  source_type: string | null;
  created_at: string;
}

export interface AdminInvestmentListResponse {
  items: AdminInvestmentItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminUserPowerWalletItem {
  wallet_address: string | null;
  unilive_id: string | null;
  value: string;
  level: number;
  level_type: number;
  effective_status: number;
}

export interface AdminUserPowerWalletListResponse {
  items: AdminUserPowerWalletItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 管理员上下文值
 */
export interface AdminContextValue extends AdminState {
  login: (walletAddress: string, signature: string, message: string) => Promise<void>;
  logout: () => void;
  clearError: () => void;
  refreshAdmin: () => Promise<void>;
}

/**
 * 数据字典项
 */
export interface DataDictionaryItem {
  name: string;
  value: string;
  comment: string | null;
}

/**
 * 数据字典列表响应
 */
export interface DataDictionaryListResponse {
  items: DataDictionaryItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 更新数据字典请求
 */
export interface UpdateDataDictionaryRequest {
  value: string;
  rich_text?: boolean;
}

/**
 * 管理员消息项
 */
export interface AdminMessageItem {
  id: number;
  message_category_id: number;
  message_category_name: string;
  title: string;
  content: string;
  language: string;
  updated_at: string;
}

/**
 * 管理员消息列表响应
 */
export interface AdminMessageListResponse {
  items: AdminMessageItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 创建消息请求
 */
export interface CreateMessageRequest {
  title: string;
  content: string;
  message_category_id: number;
  language?: string | null;
}

/**
 * 更新消息请求
 */
export interface UpdateMessageRequest {
  title?: string;
  content?: string;
  message_category_id?: number;
  language?: string;
}

/**
 * 消息分类项
 */
export interface MessageCategoryItem {
  id: number;
  name: string;
  language: string;
}

/**
 * 理财产品项
 */
export interface FinancingProductItem {
  id: number;
  name: string;
  period: number;
  min_amount: string;
  max_amount: string;
  income_ratio: string;
  updated_at: string;
}

/**
 * 理财产品列表响应
 */
export interface FinancingProductListResponse {
  items: FinancingProductItem[];
  total: number;
  page: number;
  limit: number;
}

/**
 * 创建理财产品请求
 */
export interface CreateFinancingProductRequest {
  name: string;
  period: number;
  min_amount: string;
  max_amount: string;
  income_ratio: string;
}

/**
 * 更新理财产品请求
 */
export interface UpdateFinancingProductRequest {
  name?: string;
  period?: number;
  min_amount?: string;
  max_amount?: string;
  income_ratio?: string;
}

export interface AdminUserItem {
  id: number;
  wallet_address: string;
  user_level: number;
  user_level_type: number;
  referrer_code: string | null;
  referrer_wallet_address: string | null;
  unilive_id: string | null;
  insurance_balance: string;
  insurance_switch: boolean;
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUserItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminUserBalanceItem {
  chain_id: number;
  token_symbol: string;
  token_address: string | null;
  balance: string;
  frozen_balance: string;
  available_balance: string;
}

export interface AdminUserInsuranceLogItem {
  id: number;
  trade_type: number;
  trade_item: number;
  value: string;
  before_balance: string;
  after_balance: string;
  created_at: string;
}

export interface AdminUserInsuranceLogListResponse {
  items: AdminUserInsuranceLogItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminRechargeRecordItem {
  id: number;
  user_id: number;
  user_wallet_address: string | null;
  unilive_id: string | null;
  from_address: string | null;
  to_address: string | null;
  token_symbol: string | null;
  value: string;
  hash: string | null;
  created_at: string;
}

export interface AdminRechargeRecordListResponse {
  items: AdminRechargeRecordItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminWithdrawRecordItem {
  id: number;
  user_id: number;
  user_wallet_address: string | null;
  unilive_id: string | null;
  address: string;
  token_symbol: string;
  value: string;
  poundage: string;
  actual_value: string;
  audit_status?: number | null;
  failed_reason?: string | null;
  arrived_time?: string | null;
  created_at: string;
}

export interface AdminWithdrawRecordListResponse {
  items: AdminWithdrawRecordItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminUserStatisticsItem {
  id: number;
  user_id: number;
  user_wallet_address: string | null;
  direct_count: number;
  indirect_count: number;
  team_count: number;
  personal_value: string;
  team_value: string;
  recharge_count: number;
  recharge_total_value: string;
  withdraw_count: number;
  withdraw_total_value: string;
  order_count: number;
  total_profit_loss: string;
}

export interface AdminUploadFileItem {
  id: number;
  name: string | null;
  url: string | null;
  note: string | null;
  created_at: string;
}

export interface AdminUploadFileListResponse {
  items: AdminUploadFileItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AIPredictionConfigItem {
  id: number;
  config_key: string;
  config_value: unknown;
  updated_at: string;
}

export interface AIPredictionConfigListResponse {
  items: AIPredictionConfigItem[];
  total: number;
  page: number;
  limit: number;
}

export interface UpdateAIPredictionConfigRequest {
  config_value: unknown;
}

export interface AdminUserStatisticsListResponse {
  items: AdminUserStatisticsItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminPositionItem {
  id: number;
  user_id: number;
  user_wallet_address: string | null;
  direction: string;
  open_price: string;
  close_price: string | null;
  amount: string;
  insurance_amount: string;
  profit_loss: string | null;
  timeframe: string;
  status: string;
  type: number;
  settlement_time: string;
  created_at: string;
}

export interface AdminPositionListResponse {
  items: AdminPositionItem[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminOverviewResponse {
  total_users: number;
  today_users: number;
  total_unilive_bound_users: number;
  total_recharge_usdt: string;
  today_recharge_usdt: string;
  total_recharge_taker: string;
  today_recharge_taker: string;
  total_withdraw_usdt: string;
  today_withdraw_usdt: string;
  total_withdraw_taker: string;
  today_withdraw_taker: string;
  total_investment_contract: string;
  total_investment_insurance: string;
  total_investment_internal: string;
  total_turnover: string;
  today_turnover: string;
  total_profit: string;
  today_profit: string;
}
