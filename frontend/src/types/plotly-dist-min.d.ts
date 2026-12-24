// plotly.js-dist-min ships no types; it is the plotly.js object, passed straight to the
// react-plotly.js factory.
declare module "plotly.js-dist-min" {
  const Plotly: object;
  export default Plotly;
}
