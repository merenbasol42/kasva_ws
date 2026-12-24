// Gateway bağlantısı: PIN ile giriş, komutlar ve kopunca yeniden bağlanma.

const SILENCE = 3000    // ms, robot en az saniyede bir ileti yollar
const RETRY = 1000

export class Link {
  // state: 'login' (PIN bekleniyor), 'offline' (bağlanmaya çalışıyor), 'online'
  constructor(onMessage, onState) {
    this.onMessage = onMessage
    this.onState = onState
    this.pin = localStorage.getItem('pin') ?? ''
    this.state = this.pin ? 'offline' : 'login'
    this.error = ''
    this.socket = null
    this.waiting = new Map()    // komut numarası -> bekleyen söz
    this.count = 0
    this.heard = 0
    setInterval(() => this.watch(), 500)
    document.addEventListener('visibilitychange', () => this.watch())
    if (this.pin)
      this.open()
  }

  login(pin) {
    this.pin = pin
    this.change('offline')
    this.open()
  }

  open() {
    clearTimeout(this.retry)
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = this.socket = new WebSocket(`${scheme}://${location.host}/ws`)
    this.heard = Date.now()
    socket.onopen = async () => {
      try {
        await this.send('login', { pin: this.pin })
        localStorage.setItem('pin', this.pin)
        this.change('online')
      } catch (error) {
        if (error.refused) {
          localStorage.removeItem('pin')
          this.pin = ''
          this.drop()
          this.change('login', error.message)
        }
      }
    }
    socket.onmessage = event => {
      this.heard = Date.now()
      const message = JSON.parse(event.data)
      if (message.type === 'reply')
        this.answer(message)
      else
        this.onMessage(message)
    }
    socket.onclose = () => this.lost()
  }

  answer({ id, ok, result, message }) {
    const promise = this.waiting.get(id)
    this.waiting.delete(id)
    if (ok)
      promise?.resolve(result)
    else
      promise?.reject(Object.assign(new Error(message), { refused: true }))
  }

  // Bağlantı sessizce ölmüş olabilir: WiFi kapsamından çıkıldı ya da telefon uyudu
  watch() {
    if (this.socket && Date.now() - this.heard > SILENCE)
      this.lost()
  }

  drop() {
    if (this.socket) {
      this.socket.onopen = this.socket.onmessage = this.socket.onclose = null
      this.socket.close()
      this.socket = null
    }
    for (const { reject } of this.waiting.values())
      reject(new Error('Bağlantı koptu, komutun ulaşıp ulaşmadığı bilinmiyor'))
    this.waiting.clear()
  }

  lost() {
    this.drop()
    this.change('offline')
    this.retry = setTimeout(() => this.open(), RETRY)
  }

  change(state, error = '') {
    this.state = state
    this.error = error
    this.onState()
  }

  busy() {
    return !!this.socket?.bufferedAmount
  }

  send(op, fields = {}) {
    if (this.socket?.readyState !== WebSocket.OPEN)
      return Promise.reject(new Error('Robota bağlı değil'))
    const id = ++this.count
    this.socket.send(JSON.stringify({ id, op, ...fields }))
    return new Promise((resolve, reject) => this.waiting.set(id, { resolve, reject }))
  }

  async upload(form) {
    let response
    try {
      response = await fetch('sites', {
        method: 'POST', body: form, headers: { 'X-Pin': encodeURIComponent(this.pin) },
      })
    } catch {
      throw new Error('Harita gönderilemedi, bağlantıyı denetleyin')
    }
    const answer = await response.json().catch(() => ({}))
    if (!response.ok)
      throw new Error(answer.message ?? 'Harita gönderilemedi')
    return answer.result
  }
}
