const variants = {
  success: 'badge-green',
  warning: 'bg-warning/10 text-warning',
  error: 'bg-error/10 text-error',
  info: 'badge-blue',
  default: 'badge-gray',
  orange: 'badge-orange'
}

function StatusBadge({ variant = 'default', children, icon: Icon }) {
  return (
    <span className={`badge ${variants[variant] || variants.default}`}>
      {Icon && <Icon size={12} className="mr-1" />}
      {children}
    </span>
  )
}

export default StatusBadge
