export const mapsKey = import.meta.env.VITE_GOOGLE_MAPS_KEY
let pending
window.gm_authFailure = () => window.dispatchEvent(new Event('tripwise-maps-error'))

export function loadGoogleMaps() {
  if (!mapsKey) return Promise.reject(new Error('Google Maps is unavailable. Choose a location from the TripWise list.'))
  if (window.google?.maps?.importLibrary) return Promise.resolve(window.google.maps)
  if (!pending) {
    pending = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      const timeout = setTimeout(() => script.onerror(), 10000)
      window.tripwiseMapsReady = () => {
        clearTimeout(timeout)
        delete window.tripwiseMapsReady
        resolve(window.google.maps)
      }
      const params = new URLSearchParams({ key: mapsKey, loading: 'async', callback: 'tripwiseMapsReady', v: 'weekly' })
      script.src = 'https://maps.googleapis.com/maps/api/js?' + params
      script.onerror = () => {
        clearTimeout(timeout)
        script.remove()
        delete window.tripwiseMapsReady
        pending = null
        reject(new Error('Google Maps could not load. Check the connection and retry.'))
      }
      document.head.append(script)
    })
  }
  return pending
}
