// Current visitor guidance by stable catalog ID, including for previously saved trips.
// Each source describes standard individual admission for the visit modeled in TripWise.
export const bookingPolicies = {
  'empire-state': {
    status: 'required',
    tickets: 'https://www.esbnyc.com/buy-tickets/86th-floor-observatory',
    source: 'https://www.esbnyc.com/visit/faq'
  },
  frick: {
    status: 'required',
    detail: 'Standard admission requires a timed ticket. Members have separate entry rules.',
    tickets: 'https://www.frick.org/tickets',
    source: 'https://www.frick.org/tickets'
  },
  '911-museum': {
    status: 'recommended',
    detail: 'Choose a timed entry for the museum. The outdoor memorial is free to visit.',
    tickets: 'https://www.911memorial.org/visit/visit-museum-1',
    source: 'https://911memorial.org/visit/visit-museum-1'
  },
  moma: {
    status: 'recommended',
    detail: 'Only a limited number of walk-up tickets are available.',
    tickets: 'https://visit.moma.org/select',
    source: 'https://www.moma.org/visit/tips'
  },
  morgan: {
    status: 'recommended',
    tickets: 'https://www.themorgan.org/visit',
    source: 'https://www.themorgan.org/visit'
  },
  summit: {
    status: 'recommended',
    tickets: 'https://summitov.com/tickets/',
    source: 'https://summitov.com/ultimate-guide-to-visiting-nyc/'
  },
  'top-of-the-rock': {
    status: 'recommended',
    tickets: 'https://www.rockefellercenter.com/tickets/top-of-the-rock-observation-deck/',
    source: 'https://www.rockefellercenter.com/magazine/arts-culture/top-of-the-rock/'
  },
  'one-world': {
    status: 'recommended',
    tickets: 'https://www.oneworldobservatory.com/buy-tickets/',
    source: 'https://www.oneworldobservatory.com/plan-your-visit/'
  },
  edge: {
    status: 'recommended',
    tickets: 'https://www.edgenyc.com/general-admission-tickets-2/',
    source: 'https://www.edgenyc.com/general-admission-tickets-2/'
  },
  guggenheim: {
    status: 'recommended',
    tickets: 'https://www.guggenheim.org/buy-tickets',
    source: 'https://www.guggenheim.org/plan-your-visit/visiting-faq'
  },
  whitney: {
    status: 'recommended',
    tickets: 'https://whitney.org/visit',
    source: 'https://whitney.org/visit'
  },
  intrepid: {
    status: 'recommended',
    tickets: 'https://intrepidmuseum.org/plan-your-visit/visitor-information/tickets',
    source: 'https://intrepidmuseum.org/plan-your-visit/visitor-information/tips-guidelines'
  },
  tenement: {
    status: 'recommended',
    tickets: 'https://www.tenement.org/plan-a-visit/',
    source: 'https://www.tenement.org/faqs/'
  },
  'moving-image': {
    status: 'recommended',
    tickets: 'https://movingimage.org/visit/museum-admission-tickets/',
    source: 'https://movingimage.org/visit/museum-admission-tickets/'
  },
  'liberty-ellis': {
    status: 'recommended',
    detail: 'Reserve the ferry departing from The Battery in Manhattan.',
    tickets: 'https://www.nps.gov/stli/planyourvisit/fees.htm',
    source: 'https://www.nps.gov/stli/planyourvisit/index.htm'
  },
  'brooklyn-botanic': {
    status: 'recommended',
    tickets: 'https://www.bbg.org/visit/hours',
    source: 'https://www.bbg.org/visit/hours'
  },
  'bronx-zoo': {
    status: 'recommended',
    tickets: 'https://bronxzoo.com/shop/ticket-options',
    source: 'https://bronxzoo.com/plan-your-visit/know-before-you-go'
  },
  'ny-aquarium': {
    status: 'recommended',
    tickets: 'https://nyaquarium.com/shop/ticket-options',
    source: 'https://nyaquarium.com/plan-your-visit/faqs'
  },
  'central-park-zoo': {
    status: 'recommended',
    tickets: 'https://centralparkzoo.com/shop/ticket-options',
    source: 'https://centralparkzoo.com/plan-your-visit/faqs'
  }
}
