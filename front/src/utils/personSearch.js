/** 统一人物姓名、完整拼音和首拼的检索格式，不在前端推导拼音。 */

/** 忽略大小写和全部空白，并将 ü 与无声调拼音中的 v 统一。 */
export function normalizePersonSearch(text = '') {
  return text.toLowerCase().replace(/\s+/gu, '').replace(/ü/g, 'v')
}

/** 匹配姓名及后端随姓名生成的两个检索字段，空查询保留全部人物。 */
export function matchesPersonSearch(person, keyword) {
  const query = normalizePersonSearch(keyword)
  if (!query) return true
  if (!person) return false
  return [person.name, person.name_pinyin, person.name_initials]
    .some(value => normalizePersonSearch(value).includes(query))
}

/** 名册支持组合检索。多个关键词可分别落在姓名、年份、地点或资料中的任一字段。 */
export function filterDirectory(people, { keyword, gender, life, ids, sort }) {
  const terms = keyword.trim().split(/\s+/u).filter(Boolean)
  const matches = people.filter(person => {
    if (ids && !ids.has(person.id)) return false
    if (gender && person.gender !== gender) return false
    if (life && (life === 'alive') !== person.is_alive) return false
    if (matchesPersonSearch(person, keyword)) return true
    const fields = [person.id, person.birth_date, person.death_date, person.occupation, person.address, person.biography, person.motto, person.achievements]
      .filter(Boolean).map(normalizePersonSearch)
    return terms.every(term => matchesPersonSearch(person, term) || fields.some(value => value.includes(normalizePersonSearch(term))))
  })
  return matches.sort((a, b) => {
    if (sort === 'birth' && a.birth_date !== b.birth_date) {
      if (!a.birth_date || !b.birth_date) return a.birth_date ? -1 : 1
      return a.birth_date.localeCompare(b.birth_date)
    }
    return a.name.localeCompare(b.name, 'zh-CN') || a.id.localeCompare(b.id)
  })
}
