/**
 * A smaller version of a shop photo. Imports save Shopify photos at width=900;
 * other shops' links have no width and are left alone.
 */
export const photo = (url: string, width: number): string =>
  url.replace(/([?&]width=)\d+/, `$1${width}`);
