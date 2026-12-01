# 食光排版助手

部门内部工具：把 Word 稿件一键排成部门格式，把采访原始稿智能整理成《食光榜样》推文。可在本机运行，也可以部署成网址给部门同学使用。

## 功能

- **排版导出**：一次上传多个 `.docx`，选择「就业食讯 / 食光榜样」，按部门格式统一字体、字号、行距、缩进和分页；每个文件单独下载，也可打包成 ZIP。
- **采访稿智能整理**：粘贴采访原始稿，调用智谱 GLM-4-Flash（免费）整理成《食光榜样》结构（导语、个人简介、所获荣誉、采访过程、采访结语），再自动套用排版。
- **招聘信息智能整理**：粘贴应届生求职网、BOSS 直聘等网站复制的招聘信息，自动提取企业、岗位、职责、薪资、地点、要求和投递方式，整理成《就业食讯》并排版。
- **模板下载**：新人可下载带填写说明的空白模板，照着填即可。

## Windows 本机启动

1. 安装 Python 3.10 或更新版本，勾选 **Add Python to PATH**。
2. 双击 `启动食光排版助手.bat`，首次会自动安装依赖并打开网页。
3. 也可以手动执行：

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## 配置智谱 API Key（智能整理需要）

1. 打开 <https://open.bigmodel.cn> 注册登录，进入「控制台 → API Keys」新建并复制 Key。
2. 本机临时使用：在网页左侧粘贴 Key。
3. 本机长期使用：把 `.streamlit/secrets.toml.example` 复制为 `.streamlit/secrets.toml`，填入 `ZHIPU_API_KEY`。
4. 部署成网址：在 Streamlit Community Cloud 的应用 Settings → Secrets 中填写，同学无需自己配置。

可选配置：

- `APP_PASSWORD`：设置后访问网址需要输入口令。
- `ZHIPU_MODEL`：默认 `glm-4-flash`，需要换模型时再改。

## 部署成网址

1. 在 GitHub 新建仓库，把本项目上传（**不要**上传 `.streamlit/secrets.toml`）。
2. 打开 <https://share.streamlit.io>，新建 App，选择该仓库，主文件填 `app.py`。
3. 在 Secrets 中填入：

```toml
ZHIPU_API_KEY = "你的Key"
APP_PASSWORD = "部门内部口令"
```

4. 部署完成后把网址发给部门同学即可。

## 支持栏目

- **就业食讯**：识别企业标题、公司简介、招聘岗位、岗位简介、岗位职责、岗位薪资、工作地点、任职要求、简历投递；企业标题和板块标题四号宋体加粗，正文小四、首行缩进 2 字符、单倍行距；第二家企业起自动分页；二维码及图片保持原尺寸。
- **食光榜样**：按杨柳样例生成/识别主标题、导语、个人简介、所获荣誉、采访过程、采访结语；问：/答：整段加粗，长回答的后续段落保持常规字重；超出模板宽度的图片等比例缩小。

## 重要说明

- 工具只调整格式，不主动改写、补写或删减正文。
- 智能整理会把采访文字发送给智谱模型，请勿放入身份证号、电话等敏感信息。
- 黄色高亮文字尽量保留原有格式。
- 主要支持普通 `.docx`；复杂文本框、浮动图片、SmartArt、嵌入对象、修订记录和批注不保证完整处理。
- 导出后请用 Microsoft Word 检查分页、图片位置、二维码可扫描性及字体替换。

## 项目结构

```text
app.py                       网页界面
core/formatter.py            硬编码排版规则
core/llm.py                  智谱 GLM-4-Flash 调用与结果清洗
core/interview.py            采访稿结构稿生成
core/employment.py           招聘信息结构稿生成
core/template_builder.py     空白模板生成
templates/                   栏目格式配置
samples/                     原始样例文件
.streamlit/                  页面与密钥配置
```
