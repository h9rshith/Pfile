import type { LucideIcon } from 'lucide-react';
import {
  Droplets,
  FileCheck,
  FileCode,
  FileImage,
  FileMinus,
  FileOutput,
  FilePlus,
  FileSpreadsheet,
  FileText,
  FileType,
  GitCompare,
  Globe,
  Hash,
  Image as ImageIcon,
  LayoutGrid,
  Lock,
  LockOpen,
  Merge,
  Minimize2,
  PenLine,
  Presentation,
  RotateCw,
  ScanLine,
  Scissors,
  Signature,
  Tags,
  Wrench,
} from 'lucide-react';
import type { Accent } from './theme';

export type FieldType = 'text' | 'password' | 'number' | 'select' | 'toggle' | 'textarea' | 'color' | 'range' | 'image';
export type FieldValue = string | number | boolean;
export type OptionValues = Record<string, FieldValue>;

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldDef {
  name: string;
  label: string;
  type: FieldType;
  defaultValue: FieldValue;
  options?: FieldOption[];
  placeholder?: string;
  help?: string;
  required?: boolean;
  min?: number;
  max?: number;
  step?: number;
  suffix?: string;
  showIf?: (values: OptionValues) => boolean;
}

export type ToolCategory = 'pdf-tools' | 'from-pdf' | 'to-pdf' | 'office';

export interface ToolMeta {
  id: string;
  name: string;
  short: string;
  description: string;
  category: ToolCategory;
  icon: LucideIcon;
  accent: Accent;
  extensions: string[];
  minFiles: number;
  maxFiles: number;
  popular?: boolean;
  custom?: 'editor' | 'sign';
  fields: FieldDef[];
  actionLabel: string;
}

export const CATEGORIES: Array<{ id: 'all' | ToolCategory; label: string; blurb: string }> = [
  { id: 'all', label: 'All tools', blurb: 'Every converter and PDF utility' },
  { id: 'pdf-tools', label: 'PDF tools', blurb: 'Organise, edit, protect and repair PDFs' },
  { id: 'from-pdf', label: 'From PDF', blurb: 'Turn PDFs into editable files and images' },
  { id: 'to-pdf', label: 'To PDF', blurb: 'Make PDFs from Office files, images and web pages' },
  { id: 'office', label: 'Office', blurb: 'Move between Word, Excel and PowerPoint' },
];

const PDF = ['pdf'];
const WORD = ['doc', 'docx', 'odt'];
const SLIDES = ['ppt', 'pptx', 'odp'];
const SHEETS = ['xls', 'xlsx', 'ods'];
const IMAGES = ['jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff', 'bmp'];

const text = (name: string, label: string, defaultValue: string, extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'text', defaultValue, ...extra,
});
const numberField = (name: string, label: string, defaultValue: number, extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'number', defaultValue, ...extra,
});
const select = (name: string, label: string, defaultValue: string, options: FieldOption[], extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'select', defaultValue, options, ...extra,
});
const toggle = (name: string, label: string, defaultValue: boolean, extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'toggle', defaultValue, ...extra,
});
const range = (name: string, label: string, defaultValue: number, min: number, max: number, step: number, extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'range', defaultValue, min, max, step, ...extra,
});
const color = (name: string, label: string, defaultValue: string, extra: Partial<FieldDef> = {}): FieldDef => ({
  name, label, type: 'color', defaultValue, ...extra,
});
const pagesField = (help = 'Leave empty for all pages. Use commas and ranges, for example 1, 3-5.'): FieldDef =>
  text('pages', 'Pages', '', { placeholder: 'All pages', help });
const DPI_OPTIONS: FieldOption[] = [
  { value: '72', label: '72 DPI — screen draft' },
  { value: '110', label: '110 DPI — compact' },
  { value: '150', label: '150 DPI — balanced' },
  { value: '200', label: '200 DPI — sharp' },
  { value: '300', label: '300 DPI — print' },
  { value: '600', label: '600 DPI — maximum' },
];

export const TOOLS: ToolMeta[] = [
  // ── PDF tools ────────────────────────────────────────────────────────────
  {
    id: 'merge-pdf', name: 'Merge PDF', short: 'Combine PDFs in the order you choose.',
    description: 'Join several PDFs into one document. Drag the files or use the arrows to set the page order. Bookmarks, links and page labels from each file are kept.',
    category: 'pdf-tools', icon: Merge, accent: 'blue', extensions: PDF, minFiles: 2, maxFiles: 50, popular: true, actionLabel: 'Merge PDFs', fields: [],
  },
  {
    id: 'split-pdf', name: 'Split PDF', short: 'Split by ranges or pull every page apart.',
    description: 'Cut a PDF into separate documents. Split at comma-separated ranges such as 1-3, 4-6, or export every page as its own PDF. Several files arrive together in a ZIP.',
    category: 'pdf-tools', icon: Scissors, accent: 'violet', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Split PDF',
    fields: [
      select('mode', 'Split method', 'ranges', [
        { value: 'ranges', label: 'Split at ranges (one PDF per group)' },
        { value: 'each', label: 'One PDF for every page' },
      ]),
      text('ranges', 'Page ranges', '1-3, 4-6', {
        placeholder: '1-3, 4-6, 7',
        help: 'Each comma-separated group becomes its own PDF.',
        required: true,
        showIf: (v) => v.mode === 'ranges',
      }),
      pagesField('Choose which pages to split out when using "one PDF per page".'),
    ],
  },
  {
    id: 'compress-pdf', name: 'Compress PDF', short: 'Shrink file size without losing text quality.',
    description: 'Reduce PDF size with Ghostscript by resampling images and optimising fonts and streams. Text stays sharp. If the file is already optimised, Pfile keeps the original so quality is not lost.',
    category: 'pdf-tools', icon: Minimize2, accent: 'emerald', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Compress PDF',
    fields: [
      select('level', 'Compression level', 'recommended', [
        { value: 'low', label: 'Less compression — best quality' },
        { value: 'recommended', label: 'Recommended — good balance' },
        { value: 'extreme', label: 'Extreme — smallest file' },
      ], { help: 'Lower settings downsample images more aggressively.' }),
    ],
  },
  {
    id: 'rotate-pdf', name: 'Rotate PDF', short: 'Turn all pages or only the ones you pick.',
    description: 'Rotate selected pages clockwise by 90°, 180° or 270°. Page content and annotations rotate with the page.',
    category: 'pdf-tools', icon: RotateCw, accent: 'amber', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Rotate PDF',
    fields: [
      select('angle', 'Rotation', '90', [
        { value: '90', label: '90° clockwise' },
        { value: '180', label: '180°' },
        { value: '270', label: '270° clockwise (90° counter-clockwise)' },
      ]),
      pagesField(),
    ],
  },
  {
    id: 'organize-pdf', name: 'Organize PDF', short: 'Reorder, duplicate or delete pages visually.',
    description: 'Type the pages in the exact order you want. Any page you leave out is removed. Repeat a page number to duplicate it. The first page is at position 1.',
    category: 'pdf-tools', icon: LayoutGrid, accent: 'cyan', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Organize PDF',
    fields: [
      text('order', 'New page order', '', {
        placeholder: 'e.g. 3, 1, 2',
        help: 'Leave a page out to delete it. Example: 3, 1, 2 moves page 3 first and removes the rest.',
        required: true,
      }),
    ],
  },
  {
    id: 'extract-pages', name: 'Extract Pages', short: 'Export only the pages you need as one PDF.',
    description: 'Choose single pages or ranges and Pfile writes them into a new PDF in the order you list.',
    category: 'pdf-tools', icon: FileOutput, accent: 'indigo', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Extract pages',
    fields: [text('pages', 'Pages to extract', '', { placeholder: 'e.g. 1, 3-5', required: true, help: 'Use commas for single pages and hyphens for ranges.' })],
  },
  {
    id: 'remove-pages', name: 'Remove Pages', short: 'Delete unwanted pages and keep the rest.',
    description: 'Remove the pages you list. Everything else stays in its original order. Pfile will not let you remove every page.',
    category: 'pdf-tools', icon: FileMinus, accent: 'rose', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Remove pages',
    fields: [text('pages', 'Pages to remove', '', { placeholder: 'e.g. 2, 6-8', required: true, help: 'Use commas for single pages and hyphens for ranges.' })],
  },
  {
    id: 'page-numbers', name: 'Add Page Numbers', short: 'Stamp clean, consistent numbers on every page.',
    description: 'Insert page numbers on chosen pages, with your preferred position, format, starting number, size and colour.',
    category: 'pdf-tools', icon: Hash, accent: 'blue', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Add page numbers',
    fields: [
      select('position', 'Position', 'bottom-center', [
        { value: 'bottom-center', label: 'Bottom centre' },
        { value: 'bottom-right', label: 'Bottom right' },
        { value: 'bottom-left', label: 'Bottom left' },
        { value: 'top-center', label: 'Top centre' },
        { value: 'top-right', label: 'Top right' },
        { value: 'top-left', label: 'Top left' },
      ]),
      select('format', 'Format', 'Page n of N', [
        { value: 'n', label: '1' },
        { value: 'Page n', label: 'Page 1' },
        { value: 'Page n of N', label: 'Page 1 of 10' },
        { value: 'n / N', label: '1 / 10' },
        { value: '- n -', label: '- 1 -' },
      ]),
      numberField('start', 'Start at', 1, { min: 0, max: 100000, help: 'The first numbered page gets this number.' }),
      numberField('font_size', 'Font size', 10, { min: 6, max: 48, suffix: 'pt' }),
      numberField('margin', 'Margin', 28, { min: 8, max: 120, suffix: 'pt' }),
      color('color', 'Text colour', '#334155'),
      pagesField('Leave empty to number every page. Numbering follows the listed order and skips unlisted pages.'),
    ],
  },
  {
    id: 'watermark-pdf', name: 'Add Watermark', short: 'Protect your draft with text or image marks.',
    description: 'Overlay a text or image watermark on any page. Choose a centre mark, corner mark or repeating tile pattern, with control over angle, opacity, size and colour.',
    category: 'pdf-tools', icon: Droplets, accent: 'cyan', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Add watermark',
    fields: [
      text('text', 'Watermark text', '', { placeholder: 'e.g. CONFIDENTIAL', help: 'Shown on every selected page. Uses a bundled Noto font, including Hindi.' }),
      { name: 'image', label: 'Or use an image', type: 'image', defaultValue: '', help: 'Optional PNG, JPG or WebP logo. When set, it replaces the text mark.' },
      select('position', 'Placement', 'center', [
        { value: 'center', label: 'Centre' },
        { value: 'tile', label: 'Repeat across the page (tile)' },
        { value: 'top-left', label: 'Top left' },
        { value: 'top-right', label: 'Top right' },
        { value: 'bottom-left', label: 'Bottom left' },
        { value: 'bottom-right', label: 'Bottom right' },
      ]),
      range('opacity', 'Opacity', 0.22, 0.03, 1, 0.01),
      numberField('rotation', 'Rotation', -35, { min: -180, max: 180, suffix: '°', help: 'Negative values tilt the mark upward to the right.' }),
      numberField('font_size', 'Font size', 64, { min: 10, max: 220, suffix: 'pt' }),
      color('color', 'Text colour', '#64748B'),
      toggle('bold', 'Bold text', true),
      pagesField(),
    ],
  },
  {
    id: 'protect-pdf', name: 'Protect PDF', short: 'Lock a PDF with AES-256 password encryption.',
    description: 'Encrypt your PDF so it needs a password to open. Optionally set a separate owner password and decide whether printing or copying is allowed. Passwords are never stored.',
    category: 'pdf-tools', icon: Lock, accent: 'indigo', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Protect PDF',
    fields: [
      { name: 'user_password', label: 'Password to open', type: 'password', defaultValue: '', required: true, placeholder: 'At least 1 character', help: 'You will need this password to open the PDF. Pfile cannot recover it.' },
      { name: 'owner_password', label: 'Owner password (optional)', type: 'password', defaultValue: '', placeholder: 'Auto-generated if left empty', help: 'Used to change permissions later.' },
      toggle('allow_print', 'Allow printing', true),
      toggle('allow_copy', 'Allow copying text and images', false),
    ],
  },
  {
    id: 'unlock-pdf', name: 'Unlock PDF', short: 'Remove a password from a PDF you own.',
    description: 'Remove password protection and save a clean copy. Use this only for documents you own or are authorised to modify.',
    category: 'pdf-tools', icon: LockOpen, accent: 'amber', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Unlock PDF',
    fields: [
      { name: 'password', label: 'Current password (optional)', type: 'password', defaultValue: '', placeholder: 'Leave blank if it opens without a password', help: 'Needed only if the PDF asks for a password when opened.' },
      toggle('authorized', 'I own this document or have permission to remove its password', false, { required: true }),
    ],
  },
  {
    id: 'edit-pdf', name: 'Edit PDF', short: 'Add text, shapes, highlights and images on the page.',
    description: 'Place new text, draw rectangles, ellipses and lines, highlight passages, or drop in an image. Your edits are real PDF objects added in a layer over the original page.',
    category: 'pdf-tools', icon: PenLine, accent: 'violet', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, custom: 'editor', actionLabel: 'Apply edits', fields: [],
  },
  {
    id: 'sign-pdf', name: 'Sign PDF', short: 'Draw your signature and place it on any page.',
    description: 'Draw a signature with your mouse, trackpad or finger, then click where it should go. Add it once or on several pages.',
    category: 'pdf-tools', icon: Signature, accent: 'emerald', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, custom: 'sign', actionLabel: 'Sign PDF', fields: [],
  },
  {
    id: 'compare-pdf', name: 'Compare PDF', short: 'See exactly what changed between two versions.',
    description: 'Upload the original PDF first and the revised PDF second. Pfile renders both at 100 DPI, measures pixel differences page by page, and builds a visual report with Original, Revised and Differences panels.',
    category: 'pdf-tools', icon: GitCompare, accent: 'rose', extensions: PDF, minFiles: 2, maxFiles: 2, actionLabel: 'Compare PDFs',
    fields: [],
  },
  {
    id: 'ocr-pdf', name: 'OCR PDF', short: 'Make scanned PDFs searchable and selectable.',
    description: 'Tesseract reads each page at high resolution and rebuilds the PDF at its original page size with an invisible text layer. Choose the document language for better accuracy.',
    category: 'pdf-tools', icon: ScanLine, accent: 'blue', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Run OCR',
    fields: [
      select('languages', 'Document language', 'eng', [
        { value: 'eng', label: 'English' },
        { value: 'hin', label: 'Hindi' },
        { value: 'eng+hin', label: 'English + Hindi' },
        { value: 'spa', label: 'Spanish' },
        { value: 'fra', label: 'French' },
        { value: 'deu', label: 'German' },
        { value: 'ara', label: 'Arabic' },
        { value: 'rus', label: 'Russian' },
        { value: 'por', label: 'Portuguese' },
      ], { help: 'Language data must be installed on the server. English and Hindi are included by default.' }),
      select('dpi', 'Recognition resolution', '300', [
        { value: '200', label: '200 DPI — faster' },
        { value: '300', label: '300 DPI — recommended' },
        { value: '400', label: '400 DPI — small print (slower)' },
      ]),
      pagesField('Leave empty to OCR every page.'),
    ],
  },
  {
    id: 'repair-pdf', name: 'Repair PDF', short: 'Recover a damaged or unreadable PDF.',
    description: 'Rebuild the cross-reference table, page tree and content streams. Pfile verifies every recovered page by rendering it. If MuPDF cannot rebuild the structure, Ghostscript recovery runs automatically.',
    category: 'pdf-tools', icon: Wrench, accent: 'amber', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Repair PDF',
    fields: [],
  },
  {
    id: 'pdf-metadata', name: 'PDF Metadata Editor', short: 'Edit title, author, subject and keywords.',
    description: 'Read and update the document properties stored inside a PDF. Blank fields are left unchanged, so you only edit what you need.',
    category: 'pdf-tools', icon: Tags, accent: 'cyan', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Save metadata',
    fields: [
      text('title', 'Title', '', { placeholder: 'Keep current' }),
      text('author', 'Author', '', { placeholder: 'Keep current' }),
      text('subject', 'Subject', '', { placeholder: 'Keep current' }),
      text('keywords', 'Keywords', '', { placeholder: 'comma, separated, words' }),
      text('creator', 'Creator application', '', { placeholder: 'Keep current' }),
      text('producer', 'Producer', '', { placeholder: 'Keep current' }),
    ],
  },

  // ── From PDF ─────────────────────────────────────────────────────────────
  {
    id: 'pdf-to-word', name: 'PDF to Word', short: 'Turn PDFs into editable .docx documents.',
    description: 'A layout-aware engine rebuilds paragraphs, images and tables as editable Word content, keeping positions and styling as closely as the format allows.',
    category: 'from-pdf', icon: FileText, accent: 'blue', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Convert to Word', fields: [],
  },
  {
    id: 'pdf-to-powerpoint', name: 'PDF to PowerPoint', short: 'Rebuild each page as an editable slide.',
    description: 'Text lines become native text boxes with their original size and colour, tables become PowerPoint tables, images are placed where they were. Pages with no extractable text (scans, chart-only pages) are placed as full-slide pictures.',
    category: 'from-pdf', icon: Presentation, accent: 'amber', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Convert to PowerPoint', fields: [],
  },
  {
    id: 'pdf-to-excel', name: 'PDF to Excel', short: 'Pull tables from PDFs into real spreadsheets.',
    description: 'Pfile detects ruled and whitespace-aligned tables, converts numbers, currency and percentages into real Excel values, and keeps stray text on separate per-page sheets.',
    category: 'from-pdf', icon: FileSpreadsheet, accent: 'emerald', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Convert to Excel', fields: [],
  },
  {
    id: 'pdf-to-jpg', name: 'PDF to JPG', short: 'Export pages as high-quality JPG images.',
    description: 'Render each selected page as a JPG at your chosen resolution and quality. Multiple pages are packaged in a ZIP.',
    category: 'from-pdf', icon: FileImage, accent: 'rose', extensions: PDF, minFiles: 1, maxFiles: 1, popular: true, actionLabel: 'Convert to JPG',
    fields: [
      select('dpi', 'Resolution', '150', DPI_OPTIONS),
      range('quality', 'JPG quality', 90, 30, 100, 1, { help: '90–100 keeps text crisp. Lower values create smaller files.' }),
      toggle('grayscale', 'Convert to grayscale', false),
      pagesField(),
    ],
  },
  {
    id: 'pdf-to-png', name: 'PDF to PNG', short: 'Export lossless PNG images of your pages.',
    description: 'Render each selected page as a lossless PNG. Best for diagrams, screenshots and pages you plan to edit further. Multiple pages arrive in a ZIP.',
    category: 'from-pdf', icon: FileImage, accent: 'cyan', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to PNG',
    fields: [
      select('dpi', 'Resolution', '150', DPI_OPTIONS),
      toggle('grayscale', 'Convert to grayscale', false),
      pagesField(),
    ],
  },
  {
    id: 'pdf-to-txt', name: 'PDF to TXT', short: 'Extract clean plain text from a PDF.',
    description: 'Pull the embedded text layer out in reading order as UTF-8 plain text, with optional page breaks. Scanned PDFs need OCR first.',
    category: 'from-pdf', icon: FileType, accent: 'slate', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Extract text',
    fields: [
      toggle('page_breaks', 'Keep page breaks (form feed)', true),
      pagesField(),
    ],
  },
  {
    id: 'pdf-to-html', name: 'PDF to HTML', short: 'Turn pages into a self-contained web document.',
    description: 'Each page becomes a positioned HTML section with selectable text, colours and base64-embedded images. Fonts are mapped to web-safe families.',
    category: 'from-pdf', icon: FileCode, accent: 'indigo', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to HTML', fields: [pagesField()],
  },
  {
    id: 'pdf-to-pdfa', name: 'PDF to PDF/A', short: 'Create an archival PDF/A copy for long-term storage.',
    description: 'Ghostscript writes PDF/A-2b or PDF/A-3b with an embedded sRGB output intent. Pfile checks the PDF/A marker and compares source and output pixels to report visual similarity.',
    category: 'from-pdf', icon: FileCheck, accent: 'emerald', extensions: PDF, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to PDF/A',
    fields: [
      select('level', 'PDF/A level', '2', [
        { value: '2', label: 'PDF/A-2b — recommended' },
        { value: '3', label: 'PDF/A-3b — allows embedded files' },
      ]),
    ],
  },

  // ── To PDF ───────────────────────────────────────────────────────────────
  {
    id: 'word-to-pdf', name: 'Word to PDF', short: 'Render DOC, DOCX and ODT files with LibreOffice.',
    description: 'LibreOffice performs real page layout, keeping fonts, margins, headers, footers, tables, images and page breaks. Pfile warns you before converting if a font is missing.',
    category: 'to-pdf', icon: FileText, accent: 'blue', extensions: WORD, minFiles: 1, maxFiles: 20, popular: true, actionLabel: 'Convert to PDF', fields: [],
  },
  {
    id: 'powerpoint-to-pdf', name: 'PowerPoint to PDF', short: 'Keep slide dimensions, fonts and visuals.',
    description: 'Convert PPT, PPTX and ODP presentations with LibreOffice Impress. Slides keep their original dimensions, images, charts, tables and notes layout.',
    category: 'to-pdf', icon: Presentation, accent: 'amber', extensions: SLIDES, minFiles: 1, maxFiles: 20, popular: true, actionLabel: 'Convert to PDF', fields: [],
  },
  {
    id: 'excel-to-pdf', name: 'Excel to PDF', short: 'Keep sheet layout, formulas and print settings.',
    description: 'Convert XLS, XLSX and ODS workbooks with LibreOffice Calc. Print areas, scaling, orientation, grid settings and calculated values are kept as set in the workbook.',
    category: 'to-pdf', icon: FileSpreadsheet, accent: 'emerald', extensions: SHEETS, minFiles: 1, maxFiles: 20, popular: true, actionLabel: 'Convert to PDF', fields: [],
  },
  {
    id: 'jpg-to-pdf', name: 'Image to PDF', short: 'Put JPG, PNG, WebP, TIFF or BMP images into a PDF.',
    description: 'Each image gets its own page. Choose a standard paper size with auto orientation, or fit the page to the image. EXIF rotation and transparency are handled.',
    category: 'to-pdf', icon: ImageIcon, accent: 'rose', extensions: IMAGES, minFiles: 1, maxFiles: 50, popular: true, actionLabel: 'Create PDF',
    fields: [
      select('page_size', 'Page size', 'fit', [
        { value: 'fit', label: 'Fit page to image' },
        { value: 'a4', label: 'A4' },
        { value: 'letter', label: 'US Letter' },
        { value: 'legal', label: 'US Legal' },
      ]),
      select('orientation', 'Orientation', 'auto', [
        { value: 'auto', label: 'Auto (match image)' },
        { value: 'portrait', label: 'Portrait' },
        { value: 'landscape', label: 'Landscape' },
      ], { help: 'Used with A4, Letter or Legal pages.' }),
      numberField('margin', 'Margin', 10, { min: 0, max: 30, suffix: 'mm', help: 'Ignored when the page fits the image.' }),
    ],
  },
  {
    id: 'txt-to-pdf', name: 'TXT to PDF', short: 'Typeset plain text with real Unicode fonts.',
    description: 'Pfile typesets your text in Chromium with bundled Noto fonts, keeping wrapping, page breaks, Latin and Devanagari text selectable and sharp.',
    category: 'to-pdf', icon: FileType, accent: 'slate', extensions: ['txt'], minFiles: 1, maxFiles: 1, actionLabel: 'Create PDF',
    fields: [
      select('page_size', 'Page size', 'a4', [
        { value: 'a4', label: 'A4' },
        { value: 'letter', label: 'US Letter' },
        { value: 'legal', label: 'US Legal' },
      ]),
      select('font_family', 'Body font', 'sans', [
        { value: 'sans', label: 'Sans serif (Noto Sans)' },
        { value: 'serif', label: 'Serif (Times-like)' },
      ]),
      numberField('font_size', 'Font size', 11, { min: 8, max: 24, suffix: 'pt' }),
      numberField('line_height', 'Line height', 1.55, { min: 1.1, max: 2.4, step: 0.05 }),
      numberField('margin', 'Margin', 20, { min: 10, max: 45, suffix: 'mm' }),
      toggle('page_numbers', 'Add page numbers', false),
    ],
  },
  {
    id: 'html-to-pdf', name: 'HTML to PDF', short: 'Print web pages with browser-grade CSS.',
    description: 'Headless Chromium renders your HTML, CSS, SVG and inline data images, then prints a PDF. External network requests and local file paths are blocked for safety.',
    category: 'to-pdf', icon: Globe, accent: 'cyan', extensions: ['html', 'htm'], minFiles: 1, maxFiles: 1, actionLabel: 'Convert to PDF',
    fields: [
      select('page_size', 'Paper size', 'a4', [
        { value: 'a4', label: 'A4' },
        { value: 'letter', label: 'US Letter' },
        { value: 'legal', label: 'US Legal' },
        { value: 'a3', label: 'A3' },
        { value: 'a5', label: 'A5' },
      ]),
      toggle('landscape', 'Landscape', false),
      numberField('margin', 'Margin', 12, { min: 0, max: 40, suffix: 'mm' }),
      numberField('scale', 'Scale', 1, { min: 0.5, max: 2, step: 0.05 }),
      toggle('print_background', 'Print background colours', true),
      toggle('prefer_css_page_size', 'Prefer @page size from CSS', true),
      { name: 'wait_ms', label: 'Wait after load', type: 'number', defaultValue: 350, min: 0, max: 5000, suffix: 'ms', help: 'Give inline scripts a moment to draw before printing.' },
    ],
  },

  // ── Office conversions ───────────────────────────────────────────────────
  {
    id: 'word-to-powerpoint', name: 'Word to PowerPoint', short: 'Turn headings and content into an editable deck.',
    description: 'Headings become slide titles, paragraphs become editable text, tables become native PowerPoint tables and pictures become slides. This is a structural conversion: review the layout.',
    category: 'office', icon: Presentation, accent: 'indigo', extensions: WORD, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to PowerPoint', fields: [],
  },
  {
    id: 'powerpoint-to-word', name: 'PowerPoint to Word', short: 'Convert slides into a structured Word document.',
    description: 'Each slide becomes a Word section with its text, native tables, pictures, chart data summaries and speaker notes. Design elements and positions are simplified.',
    category: 'office', icon: FileText, accent: 'blue', extensions: SLIDES, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to Word', fields: [],
  },
  {
    id: 'excel-to-word', name: 'Excel to Word', short: 'Render each sheet as a formatted Word table.',
    description: 'Every non-empty sheet becomes a landscape Word table with values, fonts, fills, alignment, borders and merged cells where they fit. Charts and images are not copied.',
    category: 'office', icon: FileText, accent: 'emerald', extensions: SHEETS, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to Word', fields: [],
  },
  {
    id: 'word-to-excel', name: 'Word to Excel', short: 'Move paragraphs and tables into worksheets.',
    description: 'Paragraphs are listed on a Text sheet, each Word table becomes its own worksheet, and inline images go on an Images sheet.',
    category: 'office', icon: FileSpreadsheet, accent: 'emerald', extensions: WORD, minFiles: 1, maxFiles: 1, actionLabel: 'Convert to Excel', fields: [],
  },
  {
    id: 'powerpoint-to-image', name: 'PowerPoint to Image', short: 'Export every slide as a JPG or PNG.',
    description: 'LibreOffice lays out each slide, then MuPDF renders it at your chosen resolution. A single slide downloads as an image; several slides are packaged as a ZIP.',
    category: 'office', icon: FileImage, accent: 'amber', extensions: SLIDES, minFiles: 1, maxFiles: 1, actionLabel: 'Export slides',
    fields: [
      select('format', 'Image format', 'jpg', [
        { value: 'jpg', label: 'JPG — smaller files' },
        { value: 'png', label: 'PNG — lossless' },
      ]),
      select('dpi', 'Resolution', '150', DPI_OPTIONS),
      range('quality', 'JPG quality', 90, 30, 100, 1),
    ],
  },
  {
    id: 'image-to-word', name: 'Image to Word', short: 'Place JPG, PNG or other images into a .docx.',
    description: 'Every image is placed on its own A4 page, centred, scaled to fit and rotated according to EXIF metadata.',
    category: 'office', icon: FilePlus, accent: 'rose', extensions: IMAGES, minFiles: 1, maxFiles: 30, actionLabel: 'Create Word file', fields: [],
  },
];

export const TOOLS_BY_ID: Record<string, ToolMeta> = Object.fromEntries(TOOLS.map((tool) => [tool.id, tool]));

export function getTool(toolId: string | undefined): ToolMeta | undefined {
  return toolId ? TOOLS_BY_ID[toolId] : undefined;
}

export function defaultOptions(tool: ToolMeta): OptionValues {
  const values: OptionValues = {};
  for (const field of tool.fields) values[field.name] = field.defaultValue;
  return values;
}
