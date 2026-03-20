import { useState } from 'react'
import GlassCard from '@/components/ui/GlassCard'
import { Button } from '@/components/ui/Button'
import Badge from '@/components/ui/Badge'
import Modal from '@/components/ui/Modal'
import { useNotifications, useGuardians } from '@/hooks/useNotifications'
import type { Guardian } from '@/types/api'

const Notifications = () => {
  const [activeTab, setActiveTab] = useState<'log' | 'guardians' | 'send'>('log')
  const [selectedStudentId] = useState<string>('')

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Parent Notification System</h1>
          <p className="text-gray-600 mt-1">
            Manage guardian contacts and send attendance notifications
          </p>
        </div>
      </div>

      {/* Custom Tabs Implementation */}
      <div className="border-b border-gray-200">
        <nav className="-mb-px flex space-x-8">
          {['log', 'guardians', 'send'].map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab as any)}
              className={`py-2 px-1 border-b-2 font-medium text-sm ${
                activeTab === tab
                  ? 'border-blue-500 text-blue-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              }`}
            >
              {tab === 'log' && '🔔 Notification Log'}
              {tab === 'guardians' && '👨‍👩‍👧 Guardian Management'}
              {tab === 'send' && '⚙️ Send Notification'}
            </button>
          ))}
        </nav>
      </div>

      {activeTab === 'log' && <NotificationLogTab />}
      {activeTab === 'guardians' && (
        <GuardianManagementTab selectedStudentId={selectedStudentId} />
      )}
      {activeTab === 'send' && <SendNotificationTab />}
    </div>
  )
}

const NotificationLogTab = () => {
  const { data: notifications, isLoading } = useNotifications({})

  const stats = {
    totalSent: 1250,
    deliveredRate: 92,
    failed: 100,
    reviewCycle: 450
  }

  const columns = [
    { header: 'Student', accessorKey: 'student_name' },
    { header: 'Guardian', accessorKey: 'guardian_name' },
    { header: 'Channel', accessorKey: 'channel' },
    { header: 'Message Type', accessorKey: 'message_type' },
    { header: 'Status', accessorKey: 'status' },
    { header: 'Sent At', accessorKey: 'sent_at' }
  ]

  return (
    <div className="space-y-6">
      {/* Stats Row */}
      <div className="grid grid-cols-4 gap-6">
        <GlassCard>
          <div className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-gray-600">Total Sent</p>
                <p className="text-2xl font-bold">{stats.totalSent}</p>
              </div>
              <div className="text-blue-600">📊</div>
            </div>
          </div>
        </GlassCard>

        <GlassCard>
          <div className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-gray-600">Delivered</p>
                <p className="text-2xl font-bold">{stats.deliveredRate}%</p>
              </div>
              <div className="text-green-600">✅</div>
            </div>
          </div>
        </GlassCard>

        <GlassCard>
          <div className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-gray-600">Failed</p>
                <p className="text-2xl font-bold text-orange-600">{stats.failed}</p>
              </div>
              <div className="text-orange-600">❌</div>
            </div>
          </div>
        </GlassCard>

        <GlassCard>
          <div className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-gray-600">Review Cycle</p>
                <p className="text-2xl font-bold">{stats.reviewCycle}</p>
              </div>
              <div className="text-purple-600">📅</div>
            </div>
          </div>
        </GlassCard>
      </div>

      {/* Simple Search Bar */}
      <div className="flex items-center space-x-4">
        <input
          type="text"
          placeholder="Search notifications..."
          className="flex-1 px-4 py-2 border border-gray-300 rounded-lg"
        />
        <Button variant="secondary">Search</Button>
      </div>

      {/* Data Table */}
      <GlassCard>
        <div className="p-6">
          <h3 className="text-lg font-semibold mb-4">Notification History</h3>
          {isLoading ? (
            <div className="space-y-3">
              {[...Array(5)].map((_, i) => (
                <div key={i} className="h-12 bg-gray-200 animate-pulse rounded"></div>
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-200">
                <thead className="bg-gray-50">
                  <tr>
                    {columns.map((col) => (
                      <th key={col.accessorKey} className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                        {col.header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="bg-white divide-y divide-gray-200">
                  {(notifications?.items || []).map((item, index) => (
                    <tr key={index}>
                      {columns.map((col) => (
                        <td key={col.accessorKey} className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                          {item[col.accessorKey as keyof typeof item]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </GlassCard>
    </div>
  )
}

const GuardianManagementTab = ({ selectedStudentId }: {
  selectedStudentId: string
}) => {
  const { data: guardians, isLoading } = useGuardians(selectedStudentId)
  const [showAddModal, setShowAddModal] = useState(false)

  return (
    <div className="space-y-6">
      {/* Student Search */}
      <GlassCard>
        <div className="p-6">
          <div className="flex items-center space-x-4">
            <div className="flex-1">
              <input
                type="text"
                placeholder="Search student by name or ID..."
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                onChange={() => {}}
              />
            </div>
            <Button variant="secondary">Search</Button>
          </div>
        </div>
      </GlassCard>

      {/* Guardian Cards */}
      {selectedStudentId && (
        <div>
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-xl font-semibold">Guardians</h3>
            <Button onClick={() => setShowAddModal(true)}>
              Add Guardian
            </Button>
          </div>

          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {[...Array(2)].map((_, i) => (
                <div key={i} className="h-32 bg-gray-200 animate-pulse rounded"></div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {guardians?.map((guardian) => (
                <GuardianCard key={guardian.id} guardian={guardian} />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Add Guardian Modal */}
      <Modal 
        isOpen={showAddModal} 
        onClose={() => setShowAddModal(false)}
        title="Add Guardian"
      >
        <AddGuardianForm 
          onSuccess={() => setShowAddModal(false)}
        />
      </Modal>
    </div>
  )
}

const GuardianCard = ({ guardian }: { guardian: Guardian }) => {
  return (
    <GlassCard>
      <div className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h4 className="font-bold text-lg">{guardian.name}</h4>
            <Badge variant="pending" label={guardian.relation} />
          </div>
          {guardian.is_primary && <span className="text-yellow-500">⭐</span>}
        </div>

        <div className="space-y-2 text-sm">
          <div className="flex items-center space-x-2">
            <span>📱</span>
            <span>{guardian.phone}</span>
          </div>
          {guardian.email && (
            <div className="flex items-center space-x-2">
              <span>📧</span>
              <span>{guardian.email}</span>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between mt-4">
          <div className="flex items-center space-x-4">
            <label className="flex items-center space-x-2">
              <input type="checkbox" defaultChecked />
              <span>SMS</span>
            </label>
            <label className="flex items-center space-x-2">
              <input type="checkbox" defaultChecked />
              <span>Email</span>
            </label>
          </div>
          <div className="flex space-x-2">
            <Button variant="secondary" size="sm">Edit</Button>
            <Button variant="danger" size="sm">Remove</Button>
          </div>
        </div>
      </div>
    </GlassCard>
  )
}

const SendNotificationTab = () => {
  const [notificationType, setNotificationType] = useState<'custom' | 'batch'>('custom')

  return (
    <div className="space-y-6">
      <div className="flex space-x-4">
        <Button
          variant={notificationType === 'custom' ? 'primary' : 'secondary'}
          onClick={() => setNotificationType('custom')}
        >
          Custom Notification
        </Button>
        <Button
          variant={notificationType === 'batch' ? 'primary' : 'secondary'}
          onClick={() => setNotificationType('batch')}
        >
          Batch Review Notification
        </Button>
      </div>

      {notificationType === 'custom' ? (
        <CustomNotificationForm />
      ) : (
        <BatchNotificationForm />
      )}
    </div>
  )
}

const CustomNotificationForm = () => {
  const [targetType, setTargetType] = useState<'individual' | 'section'>('individual')
  const [channel, setChannel] = useState<'sms' | 'email' | 'both'>('both')
  const [messageType, setMessageType] = useState<'warning_85' | 'critical_75' | 'custom'>('custom')

  return (
    <GlassCard>
      <div className="p-6">
        <h3 className="text-lg font-semibold mb-4">Send Custom Notification</h3>
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-6">
            <div>
              <label className="block text-sm font-medium mb-2">Target</label>
              <select 
                className="w-full p-2 border rounded-lg"
                value={targetType}
                onChange={(e) => setTargetType(e.target.value as any)}
              >
                <option value="individual">Individual Student</option>
                <option value="section">Section</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Channel</label>
              <select 
                className="w-full p-2 border rounded-lg"
                value={channel}
                onChange={(e) => setChannel(e.target.value as any)}
              >
                <option value="sms">SMS Only</option>
                <option value="email">Email Only</option>
                <option value="both">Both</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium mb-2">Message Template</label>
            <select 
              className="w-full p-2 border rounded-lg"
              value={messageType}
              onChange={(e) => setMessageType(e.target.value as any)}
            >
              <option value="warning_85">Warning (Below 85%)</option>
              <option value="critical_75">Critical (Below 75%)</option>
              <option value="custom">Custom Message</option>
            </select>
          </div>

          {messageType === 'custom' && (
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-2">Subject (Email)</label>
                <input type="text" className="w-full p-2 border rounded-lg" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-2">Message Body</label>
                <textarea 
                  className="w-full p-2 border rounded-lg h-32"
                  placeholder="Enter your message..."
                  maxLength={160}
                />
                <div className="text-sm text-gray-500 mt-1">
                  {160} characters remaining
                </div>
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <Button>Send Notification</Button>
          </div>
        </div>
      </div>
    </GlassCard>
  )
}

const BatchNotificationForm = () => {
  const [week, setWeek] = useState<4 | 8 | 12 | 15>(4)

  return (
    <GlassCard>
      <div className="p-6">
        <h3 className="text-lg font-semibold mb-4">Send Batch Review Notifications</h3>
        <div className="space-y-6">
          <div>
            <label className="block text-sm font-medium mb-2">Review Week</label>
            <select 
              className="w-full p-2 border rounded-lg"
              value={week}
              onChange={(e) => setWeek(parseInt(e.target.value) as any)}
            >
              <option value={4}>Week 4</option>
              <option value={8}>Week 8</option>
              <option value={12}>Week 12</option>
              <option value={15}>Week 15</option>
            </select>
          </div>

          <div className="bg-blue-50 p-4 rounded-lg">
            <p className="text-blue-800">
              Will notify 245 parents (180 by SMS, 65 by email) with attendance below threshold
            </p>
          </div>

          <div className="flex justify-end space-x-4">
            <Button variant="secondary">Preview</Button>
            <Button variant="danger">Send Batch Notifications</Button>
          </div>
        </div>
      </div>
    </GlassCard>
  )
}

const AddGuardianForm = ({ onSuccess }: {
  onSuccess: () => void
}) => {
  return (
    <div className="space-y-4">
      <div>
        <label className="block text-sm font-medium mb-2">Name</label>
        <input type="text" className="w-full p-2 border rounded-lg" />
      </div>

      <div>
        <label className="block text-sm font-medium mb-2">Relationship</label>
        <select className="w-full p-2 border rounded-lg">
          <option value="parent">Parent</option>
          <option value="guardian">Guardian</option>
          <option value="sibling">Sibling</option>
          <option value="other">Other</option>
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium mb-2">Phone (+91)</label>
        <input type="tel" className="w-full p-2 border rounded-lg" placeholder="+91XXXXXXXXXX" />
      </div>

      <div>
        <label className="block text-sm font-medium mb-2">Email</label>
        <input type="email" className="w-full p-2 border rounded-lg" />
      </div>

      <div className="space-y-2">
        <label className="flex items-center space-x-2">
          <input type="checkbox" />
          <span>Set as primary contact</span>
        </label>
        <label className="flex items-center space-x-2">
          <input type="checkbox" defaultChecked />
          <span>SMS opt-in</span>
        </label>
        <label className="flex items-center space-x-2">
          <input type="checkbox" defaultChecked />
          <span>Email opt-in</span>
        </label>
      </div>

      <div className="flex justify-end space-x-4">
        <Button variant="secondary" onClick={onSuccess}>Cancel</Button>
        <Button>Add Guardian</Button>
      </div>
    </div>
  )
}

export default Notifications