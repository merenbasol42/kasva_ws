// Küçük bir çizim yardımcısı. Ekran her seferinde baştan tarif edilir, yalnızca değişen
// öğelere dokunulur; böylece yazılan kutu ya da açık liste yeni ileti gelince bozulmaz.

const SVG = 'http://www.w3.org/2000/svg'

function describe(svg, tag, props, children) {
  return {
    svg, tag, props: props ?? {},
    children: children.flat(Infinity)
      .filter(child => child != null && child !== false && child !== '')
      .map(child => typeof child === 'object' ? child : String(child)),
  }
}
export const h = (tag, props, ...children) => describe(false, tag, props, children)
export const s = (tag, props, ...children) => describe(true, tag, props, children)

export function render(parent, items) {
  const free = [...parent.childNodes]
  const nodes = items.map(item => {
    const index = free.findIndex(node => fits(node, item))
    return index < 0 ? create(item) : free.splice(index, 1)[0]
  })
  free.forEach(node => node.remove())
  nodes.forEach((node, index) => {
    if (parent.childNodes[index] !== node)
      parent.insertBefore(node, parent.childNodes[index] ?? null)
    patch(node, items[index])
  })
}

function fits(node, item) {
  if (typeof item === 'string')
    return node.nodeType === Node.TEXT_NODE
  return node.item?.tag === item.tag && node.item.props.key === item.props.key
}

function create(item) {
  if (typeof item === 'string')
    return document.createTextNode(item)
  const node = item.svg ? document.createElementNS(SVG, item.tag) : document.createElement(item.tag)
  node.item = { tag: item.tag, props: { key: item.props.key } }
  return node
}

function patch(node, item) {
  if (typeof item === 'string') {
    if (node.data !== item)
      node.data = item
    return
  }
  const before = node.item.props
  for (const name of new Set([...Object.keys(before), ...Object.keys(item.props)])) {
    if (name !== 'key' && name !== 'value' && name !== 'checked' && before[name] !== item.props[name])
      set(node, name, item.props[name])
  }
  node.item = item
  render(node, item.children)
  // Kullanıcının değiştirebildikleri gerçek halleriyle karşılaştırılır; select'in değeri
  // seçeneklerinden sonra gelir. Yazılmakta olan kutuya dokunulmaz.
  const { value, checked } = item.props
  const typing = node.tagName === 'INPUT' && node === document.activeElement
  if (value !== undefined && node.value !== value && !typing)
    node.value = value
  if (checked !== undefined && node.checked !== checked)
    node.checked = checked
}

function set(node, name, value) {
  if (name.startsWith('on'))
    node[name] = value ?? null
  else if (value == null || value === false)
    node.removeAttribute(name)
  else
    node.setAttribute(name, value === true ? '' : value)
}
