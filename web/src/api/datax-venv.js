import request from '@/utils/request'

// Python 虚拟环境管理（admin 与 executor 共享 /data 卷）
export function getVenvList() {
  return request({
    url: '/api/venvs',
    method: 'get'
  })
}

export function removeVenv(name) {
  return request({
    url: '/api/venvs/' + encodeURIComponent(name),
    method: 'delete'
  })
}
