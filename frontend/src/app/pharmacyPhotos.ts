const images = import.meta.glob<string>('../../assets/pharmacy-{dashboard,login}.{jpg,jpeg,png,webp}', {
  eager: true,
  import: 'default',
  query: '?url',
});

export const pharmacyPhotos = {
  dashboard: Object.entries(images).find(([path]) => path.includes('/pharmacy-dashboard.'))?.[1],
  login: Object.entries(images).find(([path]) => path.includes('/pharmacy-login.'))?.[1],
};
