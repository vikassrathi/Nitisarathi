import { useMemo, useRef, useState } from 'react'
import { Download, FileText, Loader2, Files } from 'lucide-react'
import { buildForms } from './formTemplates'

const T = {
  en: { heading: 'Your application forms', sub: 'Pre-filled from what you said. Download, print, and take them to your CSC or Gram Panchayat.',
    download: 'Download PDF', downloadAll: 'Download all', toFill: 'to be filled at CSC', docs: 'Documents to attach',
    empty: 'Finish the voice conversation to get your filled forms.' },
  hi: { heading: 'आपके आवेदन फ़ॉर्म', sub: 'आपने जो बताया उससे पहले से भरे गए। डाउनलोड करें, प्रिंट करें और CSC या ग्राम पंचायत ले जाएँ।',
    download: 'PDF डाउनलोड करें', downloadAll: 'सभी डाउनलोड करें', toFill: 'CSC पर भरें', docs: 'संलग्न दस्तावेज़',
    empty: 'भरे हुए फ़ॉर्म पाने के लिए बातचीत पूरी करें।' }
}

function Value({ value, toFill }) {
  if (value && typeof value === 'object' && value.blank) {
    return <span className="inline-block min-w-[140px] border-b border-dashed border-gray-400 text-[11px] text-gray-400 italic">{toFill}</span>
  }
  if (value === undefined || value === null || value === '') {
    return <span className="inline-block min-w-[140px] border-b border-gray-300">&nbsp;</span>
  }
  return <span className="font-semibold text-gray-900">{String(value)}</span>
}

/** The printable form (also what goes into the PDF): laid out like a government application form. */
function FormPaper({ form, t, innerRef, language }) {
  const today = new Date().toLocaleDateString('en-IN')
  const main = language === 'hi' ? form.titleHi : form.title
  const other = language === 'hi' ? form.title : form.titleHi
  return (
    <div ref={innerRef} className="bg-white text-gray-800 p-8 text-[13px] leading-relaxed" style={{ width: '794px' }}>
      <div className="border-2 border-gray-800 p-4">
        <div className="border-b-2 border-gray-800 pb-3 mb-4 text-center relative">
          <p className="text-[11px] font-semibold tracking-wider text-gray-700">भारत सरकार · GOVERNMENT OF INDIA</p>
          <p className="text-[11px] text-gray-600">{form.departmentHi}{form.department ? ` · ${form.department}` : ''}</p>
          <h2 className="text-lg font-bold mt-2">{main}</h2>
          {other && other !== main && <p className="text-sm text-gray-700">{other}</p>}
          <p className="mt-1 inline-block border border-gray-500 px-2 text-[11px] font-semibold uppercase tracking-wide">
            आवेदन पत्र · Application form
          </p>
          <p className="absolute right-0 top-0 text-[10px] text-gray-500">Form no. / क्रमांक: ________</p>
        </div>

        {form.sections.map((section) => (
          <div key={section.title} className="mb-4" style={{ breakInside: 'avoid' }}>
            <p className="bg-gray-100 border border-gray-300 px-2 py-1 font-semibold text-[12px] mb-2">{section.title}</p>
            <div className="flex gap-4">
              {section.fields && (
                <table className="w-full flex-1">
                  <tbody>
                    {section.fields.map(([label, value]) => (
                      <tr key={label}>
                        <td className="py-1 pr-3 align-top text-gray-600 w-1/2">{label}</td>
                        <td className="py-1 align-top"><Value value={value} toFill={t.toFill} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {section.photo && (
                <div className="shrink-0 w-[110px] h-[130px] border border-dashed border-gray-500 flex items-center justify-center text-center text-[10px] text-gray-500 p-1">
                  Paste recent passport photo<br />हाल की पासपोर्ट फ़ोटो चिपकाएँ
                </div>
              )}
            </div>
            {section.table && (
              <table className="w-full border border-gray-300 text-[12px]">
                <thead>
                  <tr>{section.table.columns.map((c) => <th key={c} className="border border-gray-300 px-2 py-1 text-left bg-gray-50">{c}</th>)}</tr>
                </thead>
                <tbody>
                  {section.table.rows.map((row, i) => (
                    <tr key={i}>{row.map((cell, j) => <td key={j} className="border border-gray-300 px-2 py-1 font-semibold">{cell}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}

        {form.documents?.length > 0 && (
          <div className="mb-4" style={{ breakInside: 'avoid' }}>
            <p className="bg-gray-100 border border-gray-300 px-2 py-1 font-semibold text-[12px] mb-2">Documents attached / संलग्न दस्तावेज़ (self-attested / स्व-प्रमाणित)</p>
            <ul className="grid grid-cols-2 gap-x-6 gap-y-1">
              {form.documents.map((d) => <li key={d}>☐ {d}</li>)}
            </ul>
          </div>
        )}

        <div className="mt-4" style={{ breakInside: 'avoid' }}>
          <p className="bg-gray-100 border border-gray-300 px-2 py-1 font-semibold text-[12px] mb-2">Declaration / घोषणा</p>
          <p className="text-[12px]">
            I declare that the information given above is true to the best of my knowledge. I agree to my Aadhaar
            being used for verification of this application. /
            मैं घोषणा करता/करती हूँ कि ऊपर दी गई जानकारी मेरी जानकारी में सही है। इस आवेदन की जाँच के लिए मेरे आधार
            के उपयोग की मैं सहमति देता/देती हूँ।
          </p>
          <div className="flex justify-between mt-10 text-[12px]">
            <span>Date / दिनांक: {today}<br />Place / स्थान: ____________</span>
            <span className="border-t border-gray-500 pt-1 px-6 self-end">Signature / Thumb impression of applicant · आवेदक के हस्ताक्षर / अँगूठा</span>
          </div>
        </div>

        <div className="mt-5 border border-gray-500 p-2 text-[11px]" style={{ breakInside: 'avoid' }}>
          <p className="font-semibold">For office use only / केवल कार्यालय उपयोग हेतु</p>
          <div className="grid grid-cols-3 gap-4 mt-2 text-gray-600">
            <span>Application no. / आवेदन संख्या: ________</span>
            <span>Verified by / सत्यापनकर्ता: ________</span>
            <span>Approved / Rejected · स्वीकृत / अस्वीकृत</span>
          </div>
        </div>
      </div>

      {/* Tear-off acknowledgement, as on most government forms */}
      <div className="mt-4 border-t-2 border-dashed border-gray-400 pt-3 text-[11px]" style={{ breakInside: 'avoid' }}>
        <p className="text-center text-gray-500 mb-2">✂ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─</p>
        <p className="font-semibold">Acknowledgement slip / पावती रसीद · {form.short}</p>
        <p className="mt-1">Received the application of / आवेदन प्राप्त किया: <b>{form.applicant || '__________'}</b> &nbsp;
          on date / दिनांक ________ &nbsp; Application no. / आवेदन संख्या ________</p>
        <p className="mt-4 text-right">Signature & stamp of receiving official / प्राप्तकर्ता के हस्ताक्षर व मुहर</p>
      </div>

      <p className="mt-4 pt-2 border-t border-gray-200 text-[10px] text-gray-500">
        Pre-filled draft prepared by NitiSarathi from a voice conversation, in the format of the scheme's application.
        Use the official form where the office gives one; verify every detail at the CSC / Gram Panchayat before submitting. ·
        नीतिसारथी द्वारा आवाज़ से भरा गया ड्राफ्ट। दफ़्तर का आधिकारिक फ़ॉर्म हो तो उसी में ये जानकारी भरें; जमा करने से पहले CSC / ग्राम पंचायत पर जाँच लें।
      </p>
    </div>
  )
}

async function savePdf(elements, filename) {
  const { default: html2pdf } = await import('html2pdf.js')
  const options = {
    margin: 6,
    filename,
    image: { type: 'jpeg', quality: 0.95 },
    html2canvas: { scale: 2, useCORS: true },
    jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
    pagebreak: { mode: ['css', 'legacy'] }
  }
  let worker = html2pdf().set(options).from(elements[0]).toPdf()
  for (const el of elements.slice(1)) {
    worker = worker.get('pdf').then((pdf) => pdf.addPage()).from(el).toContainer().toCanvas().toPdf()
  }
  await worker.save()
}

function ApplicationForms({ results, language }) {
  const t = T[language] || T.en
  const forms = useMemo(() => (results ? buildForms(results) : []), [results])
  const [selected, setSelected] = useState(0)
  const [busy, setBusy] = useState(null)
  const paperRef = useRef(null)
  const allRefs = useRef([])

  if (!results) {
    return <div className="py-20 text-center text-text-muted">{t.empty}</div>
  }

  const form = forms[selected]
  const head = (results.profile?.family_members || []).find((m) => m.relationship === 'self')
  const base = `NitiSarathi-${(head?.name || 'family').replace(/\s+/g, '_')}`

  const downloadOne = async () => {
    setBusy('one')
    try { await savePdf([paperRef.current], `${base}-${form.id}.pdf`) } finally { setBusy(null) }
  }
  const downloadAll = async () => {
    setBusy('all')
    try { await savePdf(allRefs.current.filter(Boolean), `${base}-all-forms.pdf`) } finally { setBusy(null) }
  }

  return (
    <div className="max-w-6xl mx-auto">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="text-xl font-semibold text-text-dark">{t.heading}</h1>
          <p className="text-sm text-text-muted">{t.sub}</p>
        </div>
        <button onClick={downloadAll} disabled={busy} className="btn-secondary inline-flex items-center gap-2 text-sm">
          {busy === 'all' ? <Loader2 size={16} className="animate-spin" /> : <Files size={16} />} {t.downloadAll} ({forms.length})
        </button>
      </div>

      <div className="grid lg:grid-cols-[260px_1fr] gap-4">
        <ul className="space-y-1">
          {forms.map((f, i) => (
            <li key={f.id}>
              <button
                onClick={() => setSelected(i)}
                className={`w-full flex items-start gap-2 rounded-lg px-3 py-2 text-left text-sm ${
                  i === selected ? 'bg-primary-orange/10 text-primary-orange font-medium' : 'text-text-dark hover:bg-white'
                }`}
              >
                <FileText size={15} className="mt-0.5 shrink-0" />
                <span>{language === 'hi' ? (f.listHi || f.titleHi) : (f.id === 'family' ? f.title : f.short)}{f.id !== 'family' && (
                  <span className="block text-[11px] font-normal text-text-muted">{language === 'hi' ? f.short : (f.title.replace(` (${f.short})`, ''))}</span>
                )}</span>
              </button>
            </li>
          ))}
        </ul>

        <div className="min-w-0">
          <div className="flex flex-wrap justify-end gap-2 mb-2">
            {form.id !== 'family' && (
              <a
                href={`/api/forms/${encodeURIComponent(form.id)}/pdf${results.session_id ? `?session_id=${encodeURIComponent(results.session_id)}` : ''}`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-secondary inline-flex items-center gap-2 text-sm"
              >
                <Download size={16} /> {language === 'hi' ? 'सरकारी PDF पैकेट' : 'Official PDF Packet'}
              </a>
            )}
            <button onClick={downloadOne} disabled={busy} className="btn-primary inline-flex items-center gap-2 text-sm">
              {busy === 'one' ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} {t.download}
            </button>
          </div>
          <div className="overflow-x-auto rounded-xl shadow-card bg-gray-200 p-3">
            <div className="mx-auto shadow" style={{ width: '794px' }}>
              <FormPaper form={form} t={t} innerRef={paperRef} language={language} />
            </div>
          </div>
        </div>
      </div>

      {/* Off-screen copies of every form for "Download all" */}
      <div aria-hidden="true" style={{ position: 'absolute', left: '-10000px', top: 0 }}>
        {forms.map((f, i) => <FormPaper key={f.id} form={f} t={t} language={language} innerRef={(el) => { allRefs.current[i] = el }} />)}
      </div>
    </div>
  )
}

export default ApplicationForms
