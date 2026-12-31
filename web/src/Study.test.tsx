import { test, expect } from 'vitest'
import { measurements } from './Study'

test('repeated calls, missing and replayed observations', () => {
  const row = { sample:'X', iteration:1, source:'simulation' as const, input:50, output:2, ms:300, microCny:116 }
  const a = { baselineStudy: row }
  const b = { baselineStudy: { ...row, iteration:2, ms:100 } }
  expect(measurements([a,b,{}],'baselineStudy')).toEqual(['模拟',1,2,1,300,100,4,'0.000232'])
  expect(measurements([a,b],'candidateStudy')).toEqual(['—',0,0,2,'—','—','—','—'])
  expect(measurements([a,a],'baselineStudy')).toBeNull()
  expect(measurements([a,{baselineStudy:{...b.baselineStudy, source:'archive'}}],'baselineStudy')).toBeNull()
})
