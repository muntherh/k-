# K$ — لغة برمجة للصور والفيديو والوكلاء

K$ لغة صغيرة وسهلة، لها تيرمينال خاص، وفيها أوامر جاهزة تسوي صور وفيديوهات ووكلاء ذكاء اصطناعي بسطر واحد.

```
k$ › let pic = image("a golden falcon over Muscat", size="wide")
k$ › let bot = agent("Noor", "You write short Arabic ads")
k$ › bot.ask("إعلان لمقهى كرك")
```

## التشغيل

تحتاج **Python 3.9 أو أحدث** بس. ما في شي لازم تثبته عشان تبدأ.

```bash
python kd.py                    # يفتح تيرمينال K$
python kd.py examples/01-hello.kd   # يشغّل برنامج
python kd.py -e 'say 1 + 1'     # سطر واحد بسرعة
```

على ماك ولينكس تقدر تكتب `./kd` (بعد `chmod +x kd` أول مرة)، وعلى ويندوز `kd` (عن طريق kd.bat).

أشياء اختيارية تفتح مميزات أكثر:

| الشي | ليش |
|---|---|
| `pip install pillow` | صور تجريبية أحلى، وأمر `caption` |
| `pip install anthropic` | الوكلاء الحقيقيين (Claude) |
| [ffmpeg](https://ffmpeg.org) | الفيديو و `slideshow` |

## الوضع التجريبي والمفاتيح

بدون أي مفتاح، كل شي يشتغل **مجاناً وعلى جهازك**: الصور تطلع صور تجريبية ملونة، والفيديو تقريب بطيء على صورة، والوكيل يرد رد تجريبي. كذا تقدر تبني وتجرّب برنامجك كامل قبل ما تصرف ريال.

لما تبغى نتائج حقيقية، انسخ `.env.example` باسم `.env` جنب كودك وحط مفاتيحك:

| المفتاح | يشغّل |
|---|---|
| `OPENAI_API_KEY` | الصور من OpenAI |
| `REPLICATE_API_TOKEN` | الصور (لو ما في مفتاح OpenAI) والفيديو من Replicate |
| `ANTHROPIC_API_KEY` | الوكلاء من Claude (أو سجّل دخول مرة بـ `ant auth login`) |

**تنبيه:** كل أمر `image` أو `video` أو سؤال للوكيل في الوضع الحقيقي يصرف من رصيدك في الخدمة. الفيديو بالذات غالي، فجرّب في الوضع التجريبي أول. تقدر تجبر الوضع التجريبي بـ `demo(true)` أو `KD_DEMO=1` أو `:demo` في التيرمينال.

تقدر تغيّر الموديلات من `.env`: `KD_IMAGE_MODEL` و `KD_VIDEO_MODEL` و `KD_AGENT_MODEL`.

## اللغة في دقيقتين

```
# تعليق
let name = "Munther"              # متغير
name = "Al-Munther"               # تغيير قيمته
say "Hi ${name}", 1 + 2           # طباعة، و ${...} تحط قيمة داخل النص

fn add(a, b = 10) {               # دالة، و b لها قيمة افتراضية
  return a + b
}
fn square(x) { x * x }            # آخر سطر يرجع تلقائياً

if score >= 90 { say "A" }
elif score >= 80 { say "B" }
else { say "keep going" }

while n < 10 { n += 1 }
for item in [1, 2, 3] { say item }
for i, item in ["a", "b"] { say i, item }     # الرقم والقيمة
for key, value in {"a": 1} { say key, value }

let list = [1, 2, 3]
let me = {"name": "Munther", city: "Muscat"}
say me.city, me["name"], list[0], list.len

"k dollar" -> upper -> print     # السهم يمرر القيمة للدالة اللي بعده
use "helpers.kd"                 # يشغّل ملف ثاني ويجيب دواله
```

### الأوامر الخاصة بـ K$

| الأمر | وش يسوي |
|---|---|
| `image(prompt, size="square"/"wide"/"tall", out=path)` | يسوي صورة ويرجع مسار الملف |
| `video(prompt, seconds=5, size="wide", image=start_pic)` | يسوي فيديو |
| `slideshow([pics], seconds=2, music=file)` | يحوّل صور لفيديو (مجاني) |
| `caption(pic, "text")` | يكتب نص على صورة (مجاني) |
| `view(path)` | يفتح الملف في جهازك |
| `agent(name, role, tools=[fn1, fn2])` | وكيل ذكاء اصطناعي يتذكر المحادثة |
| `bot.ask(msg)` / `ask(bot, msg)` | تسأل الوكيل |
| `bot.reset()` | ينسى المحادثة |
| `ai("question")` | سؤال سريع بدون ذاكرة |
| `chain([bot1, bot2], task)` | كل وكيل يشتغل على جواب اللي قبله |
| `keys()` | يوريك أي مفاتيح موجودة |
| `demo(true/false)` | يشغّل أو يطفي الوضع التجريبي |

**الوكيل يقدر يستخدم دوالك:** أي دالة K$ تعطيه إياها في `tools` يقدر يناديها بنفسه. أول سطر نصي في الدالة هو الوصف اللي يقرأه الوكيل. تقدر بعد تعطيه `image` أو `video` كأدوات، فيقرر هو متى يسوي صورة.

ودوال عامة: `print len str num int round range type input push pop keys values join split upper lower trim replace has read write append exists files time now sleep random choice map filter sort reverse sum min max abs sqrt to_json from_json env error help`. اكتب `help()` أو `help(image)` في التيرمينال.

### كلمات عربية

كل كلمة محجوزة لها بديل عربي، وتقدر تخلط بينهم:

`خل`=let · `اطبع`=say · `دالة`=fn · `ارجع`=return · `اذا`=if · `والا_اذا`=elif · `والا`=else · `طالما`=while · `لكل`=for · `في`=in · `توقف`=break · `كمل`=continue · `صح`=true · `خطأ`=false · `لاشي`=nil · `و`=and · `او`=or · `مو`=not · `استخدم`=use

الأساس إنجليزي لأن الكيبورد ما يحتاج تبديل وأغلب التيرمينالات تعرض العربي مقلوب ومتقطّع، بس العربي شغّال كامل (شوف `examples/07-arabic.kd`).

## التيرمينال

| الأمر | وش يسوي |
|---|---|
| `:help` | دليل سريع |
| `:vars` | متغيراتك |
| `:keys` | المفاتيح |
| `:demo` | يبدّل الوضع التجريبي |
| `:run file.kd` | يشغّل ملف |
| `:clear` / `:quit` | يمسح الشاشة / يطلع |

لو فتحت قوس `{` أو `(` وضغطت Enter، يكمّل على السطر اللي بعده لين تسكّره.

## الأمثلة

| الملف | الفكرة |
|---|---|
| `01-hello.kd` | متغيرات وقوائم |
| `02-logic.kd` | دوال وشروط ولوبات |
| `03-images.kd` | صور ونص عليها |
| `04-video.kd` | فيديو وسلايدشو |
| `05-agent.kd` | وكيل يستخدم دالة كأداة |
| `06-studio.kd` | وكيل يكتب أفكار، K$ يحولها صور ثم فيديو |
| `07-arabic.kd` | نفس اللغة بكلمات عربية |

كل الملفات اللي تطلع تنحفظ في مجلد `kd_output` (تقدر تغيّره بـ `KD_OUT`).

## نسخة الويب (المتصفح وVercel)

مجلد `web/` فيه نفس اللغة مكتوبة بـ JavaScript: محرر على اليسار وتيرمينال على اليمين، وتشتغل في أي متصفح بدون تثبيت. الصور والفيديو فيها تجريبية ترسمها الصفحة نفسها، مجاناً.

**على Vercel:**

1. في Vercel اختار **Add New → Project** واستورد ريبو `k-`.
2. اضغط **Deploy** بدون ما تغيّر أي إعداد، لأن `vercel.json` يحدد كل شي.
3. الموقع يشتغل على طول بالوضع التجريبي.

للنتائج الحقيقية في الموقع، أضف في **Settings → Environment Variables**:

| المتغير | وش يسوي |
|---|---|
| `KD_ACCESS_CODE` | كلمة سر تختارها. بدونها الموقع ما يستخدم مفاتيحك أبداً |
| `ANTHROPIC_API_KEY` | الوكلاء |
| `OPENAI_API_KEY` أو `REPLICATE_API_TOKEN` | الصور |
| `REPLICATE_API_TOKEN` | الفيديو |
| `KD_AGENT_MODEL` | اختياري، الموديل الافتراضي claude-sonnet-5-5 |

بعدها افتح الموقع واكتب في التيرمينال `:unlock كلمة-السر`. المفاتيح تبقى في Vercel وما توصل للمتصفح أبداً. **لا تحط `KD_PUBLIC=1`** إلا إذا تبغى أي زائر يصرف من رصيدك.

دوال الموقع موجودة في `api/`: `status` و`image` و`video` و`replicate` و`agent`. والوكيل يشغّل أدواته في المتصفح، فأي دالة K$ تقدر تكون أداة له.

**داخل Claude:** نفس الصفحة تشتغل كـ artifact، والوكلاء فيها يجاوبون بـ Claude حق اللي فاتح الصفحة، مو برصيدك.

اختبارات نسخة الويب: `node tests/web_test.mjs`.

## داخل K$

نسخة الكمبيوتر مكتوبة بـ Python بدون مكتبات إجبارية: `lexer.py` يقطّع الكود، `parser.py` يبني الشجرة، `interp.py` يشغّلها، و `media.py` و `agents.py` فيها أوامر الصور والفيديو والوكلاء. الاختبارات: `python tests/run_tests.py`.
