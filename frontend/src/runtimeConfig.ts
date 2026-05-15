const trimTrailingSlash = (value: string) => value.replace(/\/+$/, '');

function browserOrigin(): string {
  if (typeof window !== 'undefined' && window.location?.origin) {
    return window.location.origin;
  }
  return '';
}

export function getApiBaseUrl(): string {
  return trimTrailingSlash(import.meta.env.VITE_API_BASE_URL || '');
}

export function getInternalApiToken(): string {
  return import.meta.env.VITE_INTERNAL_API_TOKEN || '';
}

export function getPublicApiBaseUrl(): string {
  const configured = import.meta.env.VITE_PUBLIC_API_BASE_URL || import.meta.env.VITE_API_BASE_URL || '';
  const base = configured || browserOrigin();
  const normalized = trimTrailingSlash(base);
  return normalized.endsWith('/api/v1') ? normalized : `${normalized}/api/v1`;
}

export function getPublicFrontendUrl(): string {
  const configured = import.meta.env.VITE_PUBLIC_FRONTEND_URL || '';
  return trimTrailingSlash(configured || browserOrigin() || 'http://127.0.0.1:5180');
}

export function buildWechatBookmarklet(frontendUrl = getPublicFrontendUrl()): string {
  const target = `${trimTrailingSlash(frontendUrl)}/?view=wechat-mp&auto_import=1&wechat_url=`;
  return `javascript:(()=>{const u=encodeURIComponent(location.href);window.open('${target}'+u,'_blank');})();`;
}
