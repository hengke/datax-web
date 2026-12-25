/**
 * DataX 任务树形展示纯函数集合。
 *
 * 设计约定：
 * 1. 所有新增展示字段均以 `_` 前缀命名，便于回传后端前用白名单剔除；
 * 2. `_rowKey` 为 Element-UI treeData 的唯一键：真实行用 String(id)，
 *    只读引用行用 `ref:${parentId}:${childId}`，失效占位行用 `invalid:${parentId}:${childId}`；
 * 3. 关系来源为父任务的 `childJobId`（逗号分隔 ID 串），不依赖后端改动。
 */

export const REF_KEY_PREFIX = 'ref:'
export const INVALID_KEY_PREFIX = 'invalid:'

/**
 * 解析 childJobId（逗号分隔字符串或 id 数组）为正整数 ID 列表并去重。
 * @param {string|number[]|object[]|null|undefined} value
 * @returns {number[]}
 */
export function parseChildIds(value) {
  if (value === null || value === undefined || value === '') {
    return []
  }
  const parts = Array.isArray(value) ? value : String(value).split(',')
  const seen = new Set()
  const result = []
  parts.forEach(item => {
    const raw = item && typeof item === 'object' ? item.id : item
    const id = Number(raw)
    if (Number.isInteger(id) && id > 0 && !seen.has(id)) {
      seen.add(id)
      result.push(id)
    }
  })
  return result
}

/**
 * 在 childJobId（逗号分隔串）末尾追加子任务 ID，自动去重且兼容空串/非法入参。
 * @param {string|number[]|null|undefined} childJobId
 * @param {string|number} childId
 * @returns {string} 规范化后的逗号分隔 ID 串
 */
export function appendChildId(childJobId, childId) {
  const ids = parseChildIds(childJobId)
  const id = Number(childId)
  if (Number.isInteger(id) && id > 0 && ids.indexOf(id) === -1) {
    ids.push(id)
  }
  return ids.join(',')
}

/**
 * 从 childJobId（逗号分隔串）中移除指定子任务 ID，清理多余逗号；不存在时原样规范化返回。
 * @param {string|number[]|null|undefined} childJobId
 * @param {string|number} childId
 * @returns {string} 规范化后的逗号分隔 ID 串，空则为 ''
 */
export function removeChildId(childJobId, childId) {
  const id = Number(childId)
  const ids = parseChildIds(childJobId).filter(item => item !== id)
  return ids.join(',')
}

/**
 * 由全量任务的 childJobId 反推某任务的父任务 ID 列表（排除自身）。
 * @param {Array} allJobs 全量任务列表
 * @param {string|number} jobId 当前任务 ID
 * @returns {number[]} 父任务 ID 列表（升序保持全量列表相对顺序）
 */
export function resolveParentIds(allJobs, jobId) {
  const selfId = Number(jobId)
  const parents = []
  if (!Array.isArray(allJobs) || !Number.isInteger(selfId)) {
    return parents
  }
  allJobs.forEach(job => {
    if (!job || job.id === undefined || job.id === null) {
      return
    }
    const parentId = Number(job.id)
    if (parentId === selfId || parents.indexOf(parentId) !== -1) {
      return
    }
    if (parseChildIds(job.childJobId).indexOf(selfId) !== -1) {
      parents.push(parentId)
    }
  })
  return parents
}

/**
 * 计算父任务集合差异：added = 新增的父任务 ID，removed = 被移除的父任务 ID。
 * @param {number[]|string|null|undefined} originalIds 编辑回显时的父任务 ID 集合
 * @param {number[]|string|null|undefined} nextIds 提交时的父任务 ID 集合
 * @returns {{added: number[], removed: number[]}}
 */
export function diffParentIds(originalIds, nextIds) {
  const before = parseChildIds(originalIds)
  const after = parseChildIds(nextIds)
  return {
    added: after.filter(id => before.indexOf(id) === -1),
    removed: before.filter(id => after.indexOf(id) === -1)
  }
}

/**
 * 收集某任务的全部后代任务 ID（递归 childJobId，含环保护与自身排除）。
 * 用于编辑时禁止把自身后代选为父任务，避免互为父子。
 * @param {Array} allJobs 全量任务列表
 * @param {string|number} jobId 当前任务 ID
 * @returns {number[]} 后代任务 ID 列表
 */
export function collectDescendantIds(allJobs, jobId) {
  const result = []
  if (!Array.isArray(allJobs)) {
    return result
  }
  const rootId = Number(jobId)
  if (!Number.isInteger(rootId)) {
    return result
  }
  const byId = new Map()
  allJobs.forEach(job => {
    if (job && job.id !== undefined && job.id !== null) {
      byId.set(Number(job.id), job)
    }
  })
  const visited = new Set([rootId])
  const queue = [rootId]
  while (queue.length > 0) {
    const current = queue.shift()
    const job = byId.get(current)
    if (!job) {
      continue
    }
    parseChildIds(job.childJobId).forEach(childId => {
      if (visited.has(childId)) {
        return
      }
      visited.add(childId)
      result.push(childId)
      queue.push(childId)
    })
  }
  return result
}

/**
 * 将数组转为以指定字段为键的 Map，避免模板中每行 O(n) find。
 * @param {Array} list
 * @param {string} key
 * @returns {Map}
 */
export function toMap(list, key = 'id') {
  const map = new Map()
  if (!Array.isArray(list)) {
    return map
  }
  list.forEach(item => {
    if (item && item[key] !== undefined && item[key] !== null) {
      map.set(item[key], item)
    }
  })
  return map
}

/**
 * 由全量任务的 childJobId 反推 parentIdsOf: Map<childId, number[]>，
 * 用于共享子识别、跨页子任务归属定位与搜索命中后的祖先链展开。
 * @param {Array} jobs
 * @returns {Map<number, number[]>}
 */
export function buildParentIndex(jobs) {
  const index = new Map()
  if (!Array.isArray(jobs)) {
    return index
  }
  jobs.forEach(job => {
    if (!job || !job.id) {
      return
    }
    parseChildIds(job.childJobId).forEach(childId => {
      const parents = index.get(childId) || []
      if (parents.indexOf(job.id) === -1) {
        parents.push(job.id)
      }
      index.set(childId, parents)
    })
  })
  return index
}

/**
 * 判断节点是否含可展示的子行（只读引用行永远为叶子）。
 * @param {object} row
 * @returns {boolean}
 */
export function hasChildren(row) {
  return Boolean(row && !row._ref && !row._invalid && Array.isArray(row.children) && row.children.length > 0)
}

/**
 * 是否为不可执行任何行内操作的只读行（只读引用行或失效占位行）。
 * @param {object} row
 * @returns {boolean}
 */
export function isReadonlyRow(row) {
  if (!row) {
    return true
  }
  const key = typeof row._rowKey === 'string' ? row._rowKey : ''
  return key.indexOf(REF_KEY_PREFIX) === 0 || key.indexOf(INVALID_KEY_PREFIX) === 0 || Boolean(row._ref || row._invalid)
}

/**
 * 辅助接口失败时的降级：纯分页平铺列表，但仍补齐合成展示字段。
 * @param {Array} pageRows
 * @param {object} options
 * @returns {Array}
 */
export function buildFlatRows(pageRows, options = {}) {
  const { projectMap = new Map(), parentIdsOf = new Map() } = options
  if (!Array.isArray(pageRows)) {
    return []
  }
  return pageRows.map(row => {
    const node = Object.assign({}, row)
    const parentIds = parentIdsOf.get(node.id) || []
    if (!node.projectName && node.projectId && projectMap.has(node.projectId)) {
      const project = projectMap.get(node.projectId)
      node.projectName = project.name || ''
    }
    delete node.children
    node._rowKey = String(node.id)
    node._level = 1
    node._parentIds = parentIds
    node._isRoot = true
    node._shared = parentIds.length > 1
    node._sharedCount = parentIds.length
    node._ref = false
    node._invalid = false
    node._refTargetId = null
    node._refOwnerId = null
    node._crossPageChild = false
    node._crossPageParentId = null
    node._crossPageParentName = ''
    node._crossProject = false
    node._crossExecutor = false
    node._parentProjectName = ''
    node._parentExecutorName = ''
    node._selfProjectName = node.projectName || ''
    node._selfExecutorName = ''
    return node
  })
}

/**
 * 将当前分页任务组装为增强型父子树。
 * - 跨页子任务由全量列表补全 detail，父不在当前页时作为顶层行并标记归属父；
 * - 共享子首个父下渲染真实行，其余父下渲染只读引用行（ref: 前缀）；
 * - 失效子任务 ID 渲染灰色占位行（invalid: 前缀），不报错不丢行；
 * - 通过 childAncestors 防自引用与循环引用，保证不死循环且 row-key 唯一。
 *
 * @param {Array} pageRows 当前分页行
 * @param {object} options { allJobs, projectMap, executorMap, parentIdsOf }
 * @returns {Array} 根节点数组
 */
export function buildTreeData(pageRows, options = {}) {
  const {
    allJobs = [],
    projectMap = new Map(),
    executorMap = new Map(),
    parentIdsOf = new Map()
  } = options
  if (!Array.isArray(pageRows)) {
    return []
  }

  const jobById = new Map()
  if (Array.isArray(allJobs)) {
    allJobs.forEach(item => {
      if (item && item.id !== undefined && item.id !== null) {
        jobById.set(item.id, item)
      }
    })
  }
  const pageRowIds = new Set()
  const pageChildIds = new Set()
  pageRows.forEach(row => {
    if (!row || row.id === undefined || row.id === null) {
      return
    }
    pageRowIds.add(row.id)
    jobById.set(row.id, row)
    parseChildIds(row.childJobId).forEach(childId => pageChildIds.add(childId))
  })

  const renderedIds = new Set()
  const usedKeys = new Set()

  const decorateCommon = (node, source, parent, level, parentIds) => {
    node._level = level
    node._parentIds = parentIds.slice()
    node._isRoot = level === 1
    const parentRefs = parentIdsOf.get(source.id) || []
    node._shared = parentRefs.length > 1
    node._sharedCount = parentRefs.length
    node._ref = false
    node._invalid = false
    node._refTargetId = null
    node._refOwnerId = null
    node._crossPageChild = false
    node._crossPageParentId = null
    node._crossPageParentName = ''
    if (!node.projectName && node.projectId && projectMap.has(node.projectId)) {
      const project = projectMap.get(node.projectId)
      node.projectName = project.name || ''
    }
    const parentProjectName = parent ? (parent.projectName || (projectMap.get(parent.projectId) || {}).name || '') : ''
    const parentExecutorName = parent ? ((executorMap.get(parent.jobGroup) || {}).title || '') : ''
    node._parentProjectName = parentProjectName
    node._parentExecutorName = parentExecutorName
    node._selfProjectName = node.projectName || (projectMap.get(node.projectId) || {}).name || ''
    node._selfExecutorName = (executorMap.get(node.jobGroup) || {}).title || ''
    node._crossProject = Boolean(parent && node.projectId && parent.projectId && node.projectId !== parent.projectId)
    node._crossExecutor = Boolean(parent && node.jobGroup && parent.jobGroup && node.jobGroup !== parent.jobGroup)
    return node
  }

  const decorateRef = (node, parent, level, parentIds, childId) => {
    const parentProjectName = parent.projectName || (projectMap.get(parent.projectId) || {}).name || ''
    const parentExecutorName = (executorMap.get(parent.jobGroup) || {}).title || ''
    node._rowKey = REF_KEY_PREFIX + parent.id + ':' + childId
    node._level = level
    node._parentIds = parentIds.slice()
    node._isRoot = false
    node._shared = true
    node._sharedCount = (parentIdsOf.get(childId) || []).length
    node._ref = true
    node._invalid = false
    node._refTargetId = childId
    node._refOwnerId = parent.id
    node._firstRowKey = String(childId)
    node._crossPageChild = false
    node._crossPageParentId = null
    node._crossPageParentName = ''
    if (!node.projectName && node.projectId && projectMap.has(node.projectId)) {
      const project = projectMap.get(node.projectId)
      node.projectName = project.name || ''
    }
    node._parentProjectName = parentProjectName
    node._parentExecutorName = parentExecutorName
    node._selfProjectName = node.projectName || (projectMap.get(node.projectId) || {}).name || ''
    node._selfExecutorName = (executorMap.get(node.jobGroup) || {}).title || ''
    node._crossProject = Boolean(node.projectId && parent.projectId && node.projectId !== parent.projectId)
    node._crossExecutor = Boolean(node.jobGroup && parent.jobGroup && node.jobGroup !== parent.jobGroup)
    delete node.children
    return node
  }

  const buildInvalidNode = (parent, level, parentIds, childId) => ({
    id: childId,
    jobDesc: '',
    _rowKey: INVALID_KEY_PREFIX + parent.id + ':' + childId,
    _level: level,
    _parentIds: parentIds.slice(),
    _isRoot: false,
    _shared: false,
    _sharedCount: 0,
    _ref: false,
    _invalid: true,
    _refTargetId: null,
    _refOwnerId: parent.id,
    _crossPageChild: false,
    _crossPageParentId: null,
    _crossPageParentName: '',
    _crossProject: false,
    _crossExecutor: false,
    _parentProjectName: '',
    _parentExecutorName: '',
    _selfProjectName: '',
    _selfExecutorName: ''
  })

  const buildNode = (source, ancestors, parent, level, parentIds) => {
    renderedIds.add(source.id)
    const node = Object.assign({}, source)
    node._rowKey = String(source.id)
    usedKeys.add(node._rowKey)
    decorateCommon(node, source, parent, level, parentIds)

    const childAncestors = new Set(ancestors)
    childAncestors.add(source.id)
    const nextParentIds = parentIds.concat([source.id])
    const children = []

    parseChildIds(source.childJobId).forEach(childId => {
      if (childAncestors.has(childId)) {
        return
      }
      if (renderedIds.has(childId)) {
        // 共享子：首个父下已渲染真实行，其余父下插入只读引用行
        const refKey = REF_KEY_PREFIX + source.id + ':' + childId
        if (usedKeys.has(refKey)) {
          return
        }
        const childJob = jobById.get(childId)
        if (!childJob) {
          return
        }
        usedKeys.add(refKey)
        children.push(decorateRef(Object.assign({}, childJob), node, level + 1, nextParentIds, childId))
        return
      }
      const childJob = jobById.get(childId)
      if (!childJob) {
        const invalidKey = INVALID_KEY_PREFIX + source.id + ':' + childId
        if (usedKeys.has(invalidKey)) {
          return
        }
        usedKeys.add(invalidKey)
        children.push(buildInvalidNode(node, level + 1, nextParentIds, childId))
        return
      }
      children.push(buildNode(childJob, childAncestors, node, level + 1, nextParentIds))
    })

    if (children.length > 0) {
      node.children = children
    }
    return node
  }

  // 被本页某个任务引用的子任务不作为顶层行（它会挂在父任务下）；
  // 父任务不在本页的子任务仍是顶层行。两种候选都严格保持服务端返回的相对顺序，
  // 因此服务端排序（默认 ID 升序）在顶层行上直接生效。
  const roots = []
  const collectRoots = candidates => {
    candidates.forEach(row => {
      if (!row || renderedIds.has(row.id)) {
        return
      }
      roots.push(buildNode(row, new Set(), null, 1, []))
    })
  }
  collectRoots(pageRows.filter(row => !row || !pageChildIds.has(row.id)))
  // 兜底：父子互相引用等异常数据中尚未渲染的行，按原相对顺序补为顶层行
  collectRoots(pageRows)

  // 跨页子任务：作为顶层行出现，且至少一个父任务不在当前页但在全量任务中
  roots.forEach(node => {
    const parentIds = parentIdsOf.get(node.id) || []
    const outsideParentId = parentIds.find(pid =>
      jobById.has(pid) && !pageRowIds.has(pid) && pid !== node.id
    )
    if (outsideParentId !== undefined) {
      const parentJob = jobById.get(outsideParentId)
      node._crossPageChild = true
      node._crossPageParentId = outsideParentId
      node._crossPageParentName = parentJob ? (parentJob.jobDesc || '') : ''
    }
  })

  return roots
}

/**
 * 按层级筛选条件生成展示树（返回新的节点对象，不修改原始树）。
 * - all: 不筛选；
 * - parent: 仅保留有子任务的顶层父任务；
 * - child: 展平所有子任务为顶层行；
 * - withChildren: 展平所有含子任务的任务为顶层行。
 * @param {Array} rows
 * @param {string} levelFilter
 * @returns {Array}
 */
export function filterTreeByLevel(rows, levelFilter) {
  if (!Array.isArray(rows)) {
    return []
  }
  if (levelFilter === 'parent') {
    return rows.filter(node => hasChildren(node))
  }
  if (levelFilter === 'child' || levelFilter === 'withChildren') {
    const result = []
    const collect = nodes => {
      (nodes || []).forEach(node => {
        const eligible = levelFilter === 'child' ? !node._isRoot : hasChildren(node)
        if (eligible) {
          const clone = Object.assign({}, node)
          delete clone.children
          result.push(clone)
        }
        if (Array.isArray(node.children)) {
          collect(node.children)
        }
      })
    }
    collect(rows)
    return result
  }
  return rows
}

/**
 * 装饰展示树：补充展示缩进层级与搜索/定位高亮标记。
 * @param {Array} rows
 * @param {object} state
 * @returns {Array}
 */
export function decorateDisplayTree(rows, state = {}) {
  const {
    highlightRowKey = '',
    searchHitKeys = new Set(),
    searchPathKeys = new Set()
  } = state
  const walk = (nodes, indentLevel) => (nodes || []).map(node => {
    const clone = Object.assign({}, node)
    clone._indentLevel = indentLevel
    clone._highlightTarget = Boolean(highlightRowKey && clone._rowKey === highlightRowKey)
    clone._highlightPath = searchPathKeys.has(clone._rowKey)
    clone._searchHit = searchHitKeys.has(clone._rowKey)
    if (Array.isArray(node.children)) {
      clone.children = walk(node.children, indentLevel + 1)
    }
    return clone
  })
  return walk(rows, 0)
}

/**
 * 按 _rowKey 建立索引，便于展开态同步与定位。
 * @param {Array} rows
 * @returns {Map<string, object>}
 */
export function indexRows(rows) {
  const map = new Map()
  const walk = nodes => {
    (nodes || []).forEach(node => {
      if (node._rowKey) {
        map.set(node._rowKey, node)
      }
      if (Array.isArray(node.children)) {
        walk(node.children)
      }
    })
  }
  walk(rows)
  return map
}

/**
 * 收集所有可展开（含子行）的真实行 key，用于「全部展开」。
 * @param {Array} rows
 * @returns {string[]}
 */
export function collectExpandableRowKeys(rows) {
  const keys = []
  const walk = nodes => {
    (nodes || []).forEach(node => {
      if (hasChildren(node)) {
        keys.push(node._rowKey)
        walk(node.children)
      }
    })
  }
  walk(rows)
  return keys
}

/**
 * 收集某行的后代 key（可选择是否包含自身），用于折叠父行时同步清理后代展开态。
 * @param {object} row
 * @param {boolean} includeSelf
 * @returns {string[]}
 */
export function collectDescendantKeys(row, includeSelf = false) {
  const keys = []
  if (!row) {
    return keys
  }
  if (includeSelf && row._rowKey) {
    keys.push(row._rowKey)
  }
  const walk = node => {
    (node.children || []).forEach(child => {
      if (child._rowKey) {
        keys.push(child._rowKey)
      }
      walk(child)
    })
  }
  walk(row)
  return keys
}

/**
 * 反推并收集目标行的祖先展开链（仅返回当前树中真实存在的祖先 key）。
 * @param {string} targetRowKey
 * @param {Map<number, number[]>} parentIdsOf
 * @param {Map<string, object>} rowMap
 * @returns {string[]}
 */
export function expandAncestorPath(targetRowKey, parentIdsOf = new Map(), rowMap = new Map()) {
  const target = rowMap.get(targetRowKey)
  if (!target) {
    return []
  }
  const parentIds = Array.isArray(target._parentIds) && target._parentIds.length > 0
    ? target._parentIds
    : (parentIdsOf.get(target.id) || [])
  const keys = []
  parentIds.forEach(id => {
    const key = String(id)
    if (rowMap.has(key) && keys.indexOf(key) === -1) {
      keys.push(key)
    }
  })
  return keys
}

/**
 * 递归统计实际展开的行数（用于分页语义提示中的 M）。
 * @param {Array} rows
 * @param {string[]|Set} expandedRowKeys
 * @returns {number}
 */
export function countExpandedRows(rows, expandedRowKeys) {
  const keySet = expandedRowKeys instanceof Set ? expandedRowKeys : new Set(expandedRowKeys || [])
  let count = 0
  const walk = nodes => {
    (nodes || []).forEach(node => {
      if (hasChildren(node) && keySet.has(node._rowKey)) {
        count += 1
        walk(node.children)
      }
    })
  }
  walk(rows)
  return count
}

/**
 * 在当前树中查找匹配搜索关键字的行（任务名称包含或 ID 精确匹配）。
 * @param {Array} rows
 * @param {string} keyword
 * @returns {Array}
 */
export function findSearchMatches(rows, keyword) {
  const key = String(keyword || '').trim().toLowerCase()
  const hits = []
  if (!key) {
    return hits
  }
  const walk = nodes => {
    (nodes || []).forEach(node => {
      const desc = String(node.jobDesc || '').toLowerCase()
      if (desc.indexOf(key) !== -1 || String(node.id) === key) {
        hits.push(node)
      }
      if (Array.isArray(node.children)) {
        walk(node.children)
      }
    })
  }
  walk(rows)
  return hits
}

/**
 * 对任务树做前端本地排序：顶层行与每层 children 兄弟节点按同一规则排序。
 * 不修改原树，返回新树；order 为 null 时恢复原始顺序（后端 id DESC）。
 * @param {Array} rows 基准树（baseTreeData）
 * @param {string} prop 'id' | 'jobDesc' | 'projectName'
 * @param {string} order 'ascending' | 'descending' | null
 * @returns {Array}
 */
export function sortTreeData(rows, prop, order) {
  if (!Array.isArray(rows)) {
    return []
  }
  if (!prop || !order || (order !== 'ascending' && order !== 'descending')) {
    return rows.slice()
  }
  const factor = order === 'ascending' ? 1 : -1
  const compare = (a, b) => {
    if (prop === 'id') {
      const na = Number(a.id)
      const nb = Number(b.id)
      const va = Number.isFinite(na) ? na : -Infinity
      const vb = Number.isFinite(nb) ? nb : -Infinity
      return (va - vb) * factor
    }
    const sa = a[prop] === null || a[prop] === undefined ? '' : String(a[prop])
    const sb = b[prop] === null || b[prop] === undefined ? '' : String(b[prop])
    // 空值在升序/降序下均排末尾
    if (sa === '' && sb === '') {
      return 0
    }
    if (sa === '') {
      return 1
    }
    if (sb === '') {
      return -1
    }
    return sa.localeCompare(sb, 'zh-CN') * factor
  }
  const walk = nodes => (nodes || []).slice().sort(compare).map(node => {
    if (!Array.isArray(node.children)) {
      return node
    }
    const clone = Object.assign({}, node)
    clone.children = walk(node.children)
    return clone
  })
  return walk(rows)
}

/**
 * 生成可安全回传后端的任务载荷：剔除 children 与所有下划线展示字段。
 * @param {object} row
 * @returns {object}
 */
export function sanitizeJobPayload(row) {
  const payload = {}
  if (!row || typeof row !== 'object') {
    return payload
  }
  Object.keys(row).forEach(key => {
    if (key === 'children' || key.charAt(0) === '_') {
      return
    }
    payload[key] = row[key]
  })
  return payload
}
