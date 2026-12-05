import { createContext, useContext, type ReactNode } from 'react'
import type { JobGateway } from '../application/ports'

const GatewayContext = createContext<JobGateway | null>(null)

/** 画面にはポート（JobGateway）だけを渡し、どの実装かは知らせない。 */
export function GatewayProvider({ gateway, children }: { gateway: JobGateway; children: ReactNode }) {
  return <GatewayContext.Provider value={gateway}>{children}</GatewayContext.Provider>
}

export function useGateway(): JobGateway {
  const gateway = useContext(GatewayContext)
  if (!gateway) throw new Error('GatewayProvider で囲んでください')
  return gateway
}
