import React, { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface PageHeaderProps {
  title: string
  subtitle?: string
  breadcrumb?: Array<{ label: string; href?: string }>
  actions?: ReactNode
  badge?: string
}

export default function PageHeader({ title = '', subtitle, breadcrumb, actions, badge }: PageHeaderProps) {
  const words = (title || '').split(' ')
  const lastWord = words[words.length - 1] || ''
  const otherWords = words.slice(0, -1).join(' ')

  return (
    <motion.div
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      className="flex flex-col gap-4"
    >
      {breadcrumb && (
        <motion.nav
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.1, duration: 0.3 }}
          className="flex items-center gap-2 text-xs text-muted"
        >
          {breadcrumb.map((item, i) => (
            <React.Fragment key={i}>
              {i > 0 && <span className="text-muted/50">/</span>}
              {item.href ? (
                <a
                  href={item.href}
                  className="hover:text-cyan transition-colors"
                >
                  {item.label}
                </a>
              ) : (
                <span className={i === breadcrumb.length - 1 ? 'text-primary' : 'text-muted'}>
                  {item.label}
                </span>
              )}
            </React.Fragment>
          ))}
        </motion.nav>
      )}

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.2, duration: 0.4 }}
        className="flex items-end justify-between gap-4"
      >
        <div>
          <h1 className="text-xl sm:text-2xl font-sora font-bold">
            <span className="text-primary">{otherWords} </span>
            <span className="text-gradient">{lastWord}</span>
            {badge && (
              <span className="ml-3 align-middle">
                <span className="inline-flex items-center gap-1 text-xs px-2.5 py-0.5 rounded-full bg-cyan/15 text-cyan ring-1 ring-cyan/30">
                  {badge}
                </span>
              </span>
            )}
          </h1>
          
          {subtitle && (
            <p className="mt-1 text-xs sm:text-sm text-muted">{subtitle}</p>
          )}
        </div>

        {actions && (
          <motion.div
            initial={{ opacity: 0, x: 10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.3, duration: 0.4 }}
            className="flex items-center gap-3"
          >
            {actions}
          </motion.div>
        )}
      </motion.div>
    </motion.div>
  )
}

PageHeader.displayName = 'PageHeader'