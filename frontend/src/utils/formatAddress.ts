/**
 * 格式化钱包地址为缩略格式
 * @param address - 完整的钱包地址
 * @returns 格式化后的地址（前6位+...+后4位）
 */
export function formatAddress(address: string): string {
  if (!address || address.length < 10) {
    return address;
  }
  
  return `${address.slice(0, 6)}...${address.slice(-4)}`;
}
