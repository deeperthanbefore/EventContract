import AdminLayout from '../../components/admin/AdminLayout'
import ContractOrderTable from '../../components/admin/ContractOrderTable'

export default function ContractOrderManagementPage() {
  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">合约订单</h1>
        </div>
        <ContractOrderTable />
      </div>
    </AdminLayout>
  )
}
