import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import tseslint from 'typescript-eslint'

// クリーンアーキテクチャの依存ルール: 内側の層は外側の層を import できない
const forbid = (...layers) => ({
  'no-restricted-imports': ['error', {
    patterns: layers.map((layer) => ({
      group: [`**/${layer}/*`, `**/${layer}`],
      message: `この層から ${layer} 層には依存できません（依存は外側 → 内側の一方向）`,
    })),
  }],
})

export default tseslint.config(
  { ignores: ['dist'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: { ecmaVersion: 2020, globals: globals.browser },
    plugins: { 'react-hooks': reactHooks },
    rules: reactHooks.configs.recommended.rules,
  },
  { files: ['src/domain/**'], rules: forbid('application', 'infrastructure', 'presentation', 'di') },
  { files: ['src/application/**'], rules: forbid('infrastructure', 'presentation', 'di') },
  { files: ['src/infrastructure/**'], rules: forbid('presentation', 'di') },
  { files: ['src/presentation/**'], rules: forbid('infrastructure') },
  // テストは実装を組み合わせて確かめるので対象外
  { files: ['**/*.test.ts', '**/*.test.tsx'], rules: { 'no-restricted-imports': 'off' } },
)
