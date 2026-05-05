---
phase: 3
slug: frontend-multi-page-migration
status: draft
shadcn_initialized: false
preset: none
created: 2026-05-05
---

# Phase 3 — UI Design Contract

> Visual and interaction contract for frontend multi-page migration. Generated from existing `index.html` design system.

---

## Design System

| Property | Value |
|----------|-------|
| Tool | Tailwind CSS (CDN) |
| Preset | Custom colors injected via `tailwind.config` inline script |
| Component library | None (vanilla JS) |
| Icon library | Font Awesome 4.7.0 |
| Font | Inter (`font-inter`) |

### Tailwind Custom Config

```javascript
tailwind.config = {
  theme: {
    extend: {
      colors: {
        primary: '#1e40af',
        secondary: '#3b82f6',
        accent: '#06b6d4',
        success: '#10b981',
        warning: '#f59e0b',
        danger: '#ef4444',
        dark: '#1f2937',
        light: '#f8fafc'
      },
      fontFamily: { inter: ['Inter', 'sans-serif'] },
      animation: {
        'fade-in': 'fadeIn 0.5s ease-in-out',
        'slide-up': 'slideUp 0.3s ease-out',
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'bounce-subtle': 'bounceSubtle 2s infinite',
      }
    }
  }
}
```

### Custom CSS Utilities (from `index.html` `<style>`)

| Class | Definition |
|-------|------------|
| `.gradient-bg` | `linear-gradient(135deg, #667eea 0%, #764ba2 100%)` — navigation bar background |
| `.card-shadow` | `0 10px 25px -5px rgba(0,0,0,0.1), 0 10px 10px -5px rgba(0,0,0,0.04)` |
| `.hover-lift` | `translateY(-5px)` + deeper shadow on hover |
| `.filter-container` | `linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%)` + border |
| `.stat-card` | white-to-light gradient, hover lift |
| `.loading-spinner` | 40px blue spinner |
| `.modal-backdrop` | `backdrop-filter: blur(8px)` |
| `.nav-link` | `px-4 py-2 rounded-md transition-colors duration-200` |
| `.nav-link.active` | `bg-white/20 text-white` |
| `.nav-link:not(.active)` | `bg-transparent text-white/80` |
| `.nav-link:hover:not(.active)` | `bg-white/15 text-white/95` |
| `.resizable-th` | draggable column resize handles |
| `.sortable-header` | flex row with gap-4px, sort indicator |
| `.sort-indicator` | `#9ca3af` default, `#1e40af` when active |

---

## Spacing Scale

Declared values (Tailwind default + custom):

| Token | Value | Usage (from codebase) |
|-------|-------|----------------------|
| xs | 4px | Icon gaps, inline padding, sort indicator gap |
| sm | 8px | Compact element spacing, card padding-inner |
| md | 16px | Default element spacing (`p-4`, `px-4`, `gap-4`) |
| lg | 24px | Section padding (`p-6`), form group spacing |
| xl | 32px | Layout gaps (`p-8` on login card), major section breaks |
| 2xl | 48px | Page-level horizontal padding (`max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8`) |

Exceptions:
- Dropdown input width fixed at `180px` (date, portfolio type, account, holder filters)
- Dropdown padding reduced to `0.4rem 0.5rem`
- Table container max-height: `600px`
- Login card max-width: `max-w-md` (448px)
- Stat cards grid: `repeat(auto-fit, minmax(120px, 1fr))`

---

## Typography

| Role | Size | Weight | Line Height | Usage |
|------|------|--------|-------------|-------|
| Body | 16px (text-base) | 400 (normal) | 1.5 | Default body text |
| Label | 14px (text-sm) | 500 (medium) | 1.5 | Form labels, filter labels |
| Heading | 20px (text-xl) | 600 (semibold) | 1.2 | Section headings (`h2`), page titles |
| Display | 28px (text-2xl) | 700 (bold) | 1.2 | Login title, brand heading |

Additional sizes used:
- `text-xs` (12px): sort indicator, helper text
- `text-lg` (18px): stat card values
- `font-medium` (500): button text, nav links
- `font-bold` (700): display headings, emphasized data

---

## Color

| Role | Value | Usage |
|------|-------|-------|
| Dominant (60%) | `#f8fafc` (gray-50) | Page background (`bg-gray-50`) |
| Secondary (30%) | `#ffffff` | Cards, modals, content surfaces (`bg-white`) |
| Accent (10%) | `#1e40af` (primary) | Primary buttons, active nav, links, sort indicators |
| — | `#3b82f6` (secondary) | Icons, secondary highlights, spinner |
| — | `#06b6d4` (accent) | Accent highlights (rarely used) |
| Destructive | `#ef4444` (danger) | Error states, delete actions, danger buttons |
| Success | `#10b981` | Success messages, positive data |
| Warning | `#f59e0b` | Warning states, cautionary data |

### Gradient Surfaces

| Surface | Gradient |
|---------|----------|
| Navigation bar | `linear-gradient(135deg, #667eea 0%, #764ba2 100%)` |
| Filter container | `linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%)` |
| Stat card | `linear-gradient(135deg, #ffffff 0%, #f8fafc 100%)` |

### Accent Reserved For

- Primary action buttons (`bg-primary`, `hover:bg-blue-700`)
- Active navigation state (`bg-white/20` on gradient nav)
- Active sort indicators (`text-primary`)
- Focus rings (`focus:ring-primary`)
- Links and interactive highlights

---

## Component Patterns

### Cards
- White background (`bg-white`), `rounded-2xl`, `shadow-xl`
- Hover: `hover-lift` class (translateY + deeper shadow)
- Padding: `p-8` for major cards, `p-4` for compact cards

### Buttons
- Primary: `bg-primary text-white py-3 rounded-lg hover:bg-blue-700`
- Secondary: `bg-gray-500 text-white px-4 py-2 rounded-lg hover:bg-gray-600`
- Danger: `bg-danger text-white` (for delete actions)
- All buttons: `transition-colors duration-200`

### Form Inputs
- `w-full px-4 py-2 border border-gray-300 rounded-lg`
- Focus: `focus:ring-2 focus:ring-primary focus:border-transparent`
- Transition: `transition-all duration-200`

### Tables
- Sortable headers with `sortable-header` class
- Resizable columns with `resizable-th` + `.resize-handle`
- Striped rows (Tailwind default `even:bg-gray-50` or similar)
- Max height container: `table-container` (600px)

### Navigation
- Sticky top nav with `gradient-bg`, `shadow-lg`, `z-50`
- Height: `h-16`
- Links: white text, `rounded-md`, active state `bg-white/20`
- Logo + title left, nav links center, user info + logout right

### Modals
- `modal-backdrop` with `backdrop-filter: blur(8px)`
- Centered card with white background
- Not explicitly implemented in current codebase but pattern established

---

## Page Structure

### Login Page (`login.html`)
- Full-screen centering: `min-h-screen flex items-center justify-center bg-gray-50 p-4`
- Card: `max-w-md`, `bg-white rounded-2xl shadow-xl p-8 animate-fade-in`
- Icon: `fa-line-chart` in `bg-primary/10` circle
- Title: "数据分析" — text-2xl font-bold
- Form: username + password inputs, login button
- Error: `bg-red-50 border border-red-200 text-red-600`
- **Does NOT load Chart.js** (performance requirement)

### Dashboard Page (`dashboard.html`)
- Same nav bar as current `mainContent`
- Two sections: 投资明细 (detail table) and 投资收益 (returns chart)
- Filter bar with `filter-container` styling
- Data table with sortable columns
- Statistics cards grid (`stat-card`)
- Chart container for Chart.js visualization

### Admin Page (`admin.html`)
- Same nav bar, admin-only access
- User list table (reuse table pattern from dashboard)
- Add/Edit user modal/form
- Permission configuration form (accounts multi-select, holders multi-select, coefficient input)
- Delete confirmation dialog

### Reports Page (`reports.html`)
- Placeholder structure
- Export buttons, batch operation UI
- Minimal implementation for Phase 3

---

## Copywriting Contract

All copy in **Chinese (zh-CN)** — matching existing application language.

| Element | Copy |
|---------|------|
| Primary CTA (login) | 登录 |
| Primary CTA (logout) | 退出登录 |
| Empty state heading | 暂无数据 |
| Empty state body | 当前筛选条件下没有符合条件的数据，请调整筛选条件 |
| Error state | 数据查询失败，请稍后重试 |
| Login error | 用户名或密码错误，请重试 |
| Validation error | 请输入用户名和密码 |
| Destructive confirmation (delete user) | 删除用户: 确定要删除用户 {username} 吗？此操作不可撤销。 |
| Destructive confirmation (logout) | 退出登录: 确定要退出登录吗？ |

---

## Animation & Motion

| Animation | Duration | Easing | Usage |
|-----------|----------|--------|-------|
| fade-in | 0.5s | ease-in-out | Page load, card appearance |
| slide-up | 0.3s | ease-out | Content reveal |
| pulse-slow | 3s | cubic-bezier(0.4, 0, 0.6, 1) | Loading indicators |
| bounce-subtle | 2s | ease | Attention drawing |
| hover-lift | 0.3s | ease | Card/button hover |
| spinner | 1s | linear | Loading spinner |

---

## Responsive Breakpoints

Following Tailwind defaults:

| Breakpoint | Width | Usage in codebase |
|------------|-------|-------------------|
| default | < 640px | Single column layouts, stacked filters |
| sm | 640px | `sm:px-6` on container |
| md | 768px | `md:grid-cols-4` for filter grid, `md:space-x-3` for nav |
| lg | 1024px | `lg:px-8` on container |

---

## Registry Safety

| Registry | Blocks Used | Safety Gate |
|----------|-------------|-------------|
| N/A | N/A | Not applicable — vanilla JS project, no shadcn |

---

## Checker Sign-Off

- [ ] Dimension 1 Copywriting: PASS
- [ ] Dimension 2 Visuals: PASS
- [ ] Dimension 3 Color: PASS
- [ ] Dimension 4 Typography: PASS
- [ ] Dimension 5 Spacing: PASS
- [ ] Dimension 6 Registry Safety: PASS

**Approval:** pending
