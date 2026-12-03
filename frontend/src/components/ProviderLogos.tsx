'use client'

import React from 'react'

interface LogoProps {
  size?: number
  className?: string
}

const PROVIDER_COLORS: Record<string, string> = {
  asaas: '#0030B9',
  asaas_sandbox: '#0030B9',
  mercadopago: '#009EE3',
  pagseguro: '#00A868',
  google_calendar: '#4285F4',
  email: '#1A82E2',
  sendgrid: '#1A82E2',
  rdstation_crm: '#0F2B46',
  rdstation_marketing: '#0F2B46',
  contaazul: '#1E6BF1',
  slack: '#4A154B',
  default: '#6366F1',
}

const PROVIDER_LETTERS: Record<string, string> = {
  asaas: 'A',
  asaas_sandbox: 'A',
  mercadopago: 'MP',
  pagseguro: 'PB',
  google_calendar: 'GC',
  email: 'SG',
  sendgrid: 'SG',
  rdstation_crm: 'RD',
  rdstation_marketing: 'RD',
  contaazul: 'CA',
  slack: 'S',
}

const GenericLogo: React.FC<LogoProps & { letter?: string; color?: string }> = ({
  size = 48,
  className = '',
  letter = '?',
  color = '#6366F1',
}) => (
  <svg width={size} height={size} viewBox="0 0 48 48" className={className}>
    <rect width="48" height="48" rx="10" fill={color} />
    <text
      x="50%"
      y="55%"
      textAnchor="middle"
      fill="white"
      fontFamily="Arial, sans-serif"
      fontWeight="bold"
      fontSize={letter.length > 1 ? '16' : '20'}
      dy=".1em"
    >
      {letter}
    </text>
  </svg>
)

interface ProviderLogoProps extends LogoProps {
  provider: string
}

export const ProviderLogo: React.FC<ProviderLogoProps> = ({ provider, size = 48, className = '' }) => {
  const normalizedProvider = provider.toLowerCase()
  const color = PROVIDER_COLORS[normalizedProvider] || PROVIDER_COLORS.default
  const letter = PROVIDER_LETTERS[normalizedProvider] || (provider.charAt(0).toUpperCase() || '?')
  return <GenericLogo size={size} className={className} letter={letter} color={color} />
}

export default ProviderLogo
