import type { JobGateway } from '../application/ports'
import { HttpJobGateway } from '../infrastructure/httpJobGateway'
import { MockJobGateway } from '../infrastructure/mockJobGateway'

/**
 * Composition Root: どの実装を使うかを決める唯一の場所。
 * VITE_API_MODE=mock でバックエンドなしの動作確認ができる。
 */
export function createGateway(env: ImportMetaEnv = import.meta.env): JobGateway {
  switch (env.VITE_API_MODE) {
    case 'mock':
      return new MockJobGateway()
    default:
      return new HttpJobGateway(env.VITE_API_BASE_URL ?? '/api')
  }
}
