/** cytoscape-fcose 2.2.0 ships no types: it is one Cytoscape extension. */
declare module "cytoscape-fcose" {
  import type { Ext } from "cytoscape";
  const extension: Ext;
  export default extension;
}
