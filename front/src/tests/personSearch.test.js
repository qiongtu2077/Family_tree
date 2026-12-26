import { describe, expect, it } from 'vitest'
import { filterDirectory, matchesPersonSearch, normalizePersonSearch } from '../utils/personSearch'

const person = {
  id: 'p:zhang-mingyuan',
  name: '张明远',
  name_pinyin: 'zhangmingyuan',
  name_initials: 'zmy'
}

describe('人物检索规范化', () => {
  it.each([
    [' ZHANG\tMING\nYUAN ', 'zhangmingyuan'],
    [' 张\u3000明\u00a0远 ', '张明远'],
    [' LÜ\u3000YUN ', 'lvyun'],
    [' \t\n\u3000\u00a0', '']
  ])('将 %j 规范化为 %j', (input, expected) => {
    expect(normalizePersonSearch(input)).toBe(expected)
  })

  it('省略参数时得到空查询', () => {
    expect(normalizePersonSearch()).toBe('')
  })
})

describe('人物姓名、全拼与首拼检索', () => {
  it.each(['张明远', '明远', ' 张 明 远 ', 'zhangmingyuan', ' ZHANG MING YUAN ', 'mingyuan', 'zmy', ' Z\tM\nY '])('以 %j 命中同一人物', keyword => {
    expect(matchesPersonSearch(person, keyword)).toBe(true)
  })

  it('把 ü 拼写与 v 拼写视为同一全拼', () => {
    expect(matchesPersonSearch({ name: '吕云', name_pinyin: 'lvyun', name_initials: 'ly' }, ' LÜ YUN ')).toBe(true)
  })

  it.each(['', ' \t\n\u3000'])('空查询 %j 匹配全部人物', keyword => {
    expect(matchesPersonSearch(person, keyword)).toBe(true)
  })

  it('缺少可选检索字段的人物仍可按中文搜索', () => {
    expect(matchesPersonSearch({ name: '张明远' }, '明 远')).toBe(true)
    expect(matchesPersonSearch({ name: '张明远' }, 'zmy')).toBe(false)
  })

  it('不把人物 ID 或其它资料当作姓名检索字段', () => {
    const record = { ...person, occupation: '医生' }
    expect(matchesPersonSearch(record, '李')).toBe(false)
    expect(matchesPersonSearch(record, '医生')).toBe(false)
    expect(matchesPersonSearch(record, 'p:zhang-mingyuan')).toBe(false)
  })
})

describe('人物名册组合筛选', () => {
  const records = [
    { ...person, id: 'a', gender: 'M', is_alive: true, occupation: '教师', address: '南京', birth_date: '1990-10-09' },
    { ...person, id: 'b', gender: 'M', is_alive: false, occupation: '木工', address: '苏州', birth_date: '1950-01-01' },
    { id: 'c', name: '张霞', gender: 'F', is_alive: true, biography: '少时曾在南京读书' }
  ]
  it('同名者可用首拼、职业和地点组合区分', () => {
    expect(filterDirectory(records, { keyword: 'ZMY 教师 南京' }).map(item => item.id)).toEqual(['a'])
    expect(filterDirectory(records, { keyword: '南京', gender: 'F' }).map(item => item.id)).toEqual(['c'])
    expect(filterDirectory(records, { keyword: '1950', life: 'deceased' }).map(item => item.id)).toEqual(['b'])
  })
  it('先限制可见范围再排序，不变更原始名册', () => {
    expect(filterDirectory(records, { keyword: '', sort: 'birth', ids: new Set(['a', 'b']) }).map(item => item.id)).toEqual(['b', 'a'])
    expect(filterDirectory(records, { keyword: '', sort: 'birth' }).at(-1).id).toBe('c')
    expect(filterDirectory(records, { keyword: '', life: 'alive', ids: new Set() })).toEqual([])
    expect(records.map(item => item.id)).toEqual(['a', 'b', 'c'])
  })
})
