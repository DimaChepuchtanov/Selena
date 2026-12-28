const VK_COMMUNITY_URL = 'https://vk.ru/club209908230';

export function VkLink({ className = '', showText = false }) {
  return <a className={className} href={VK_COMMUNITY_URL} target="_blank" rel="noopener noreferrer"
    aria-label="Selena Znaju ВКонтакте (откроется в новой вкладке)" title="Selena Znaju ВКонтакте">
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M12.84 17.73c-6.02 0-9.46-4.13-9.6-11h3.02c.1 5.04 2.32 7.18 4.08 7.62V6.73h2.84v4.36c1.74-.19 3.57-2.17 4.18-4.36h2.84c-.47 2.69-2.46 4.67-3.87 5.48 1.41.65 3.68 2.38 4.54 5.52h-3.13c-.67-2.1-2.34-3.72-4.56-3.94v3.94z" fill="currentColor"/>
    </svg>
    {showText && <span>Мы ВКонтакте</span>}
  </a>;
}
