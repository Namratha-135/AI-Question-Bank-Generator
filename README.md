# AI-Based Question Bank Generator with Bloom's Level Analyzer

## Project Overview
An AI-powered web application that generates multiple-choice and descriptive questions from uploaded PDF study materials using Google Gemini AI. It classifies questions according to Bloom's Taxonomy and automatically allocates marks.

## Features
- Upload PDF study materials.
- Extract text from PDF documents.
- Generate MCQs and descriptive questions using Gemini AI.
- Classify questions into six Bloom's Taxonomy levels.
- Customize the number of questions.
- Set total marks for the question paper.
- Automatically allocate marks.
- Visualize Bloom's level distribution using charts.
- Extract existing questions from PDFs.
- Download question papers in PDF and Word formats.
- Display question bank summaries.

## Technologies Used
- Python
- Flask
- HTML, CSS, JavaScript
- Google Gemini API
- PyPDF2
- ReportLab
- python-docx
- Chart.js

## Installation and Setup

### 1. Clone the repository
```bash
git clone https://github.com/Namratha-135/AI-Question-Bank-Generator.git
```

### 2. Navigate to the project folder
```bash
cd AI-Question-Bank-Generator
```

### 3. Create a virtual environment
```bash
python -m venv .venv
```

### 4. Activate the virtual environment
```bash
.venv\Scripts\activate
```

### 5. Install dependencies
```bash
pip install -r requirements.txt
```

### 6. Configure Gemini API key

Create a `.env` file in the project folder:

```env
GEMINI_API_KEY=your_api_key_here
```

### 7. Run the application
```bash
python main.py
```

Open your browser at:
`http://127.0.0.1:5000/`

## How It Works
1. Upload a PDF containing study material.
2. Enter the required number of MCQs and descriptive questions.
3. Specify the total marks.
4. The application extracts the PDF text.
5. Gemini AI generates and classifies questions.
6. Marks are allocated automatically.
7. View the generated questions and Bloom's level chart.
8. Download the question paper in PDF or Word format.

## Screenshots

### Home Page
![Home Page](screenshots/home.png)

### Generated Questions
![Generated Questions](screenshots/generated_questions.png)

### Bloom's Level Chart
![Bloom Chart](screenshots/bloom_chart.png)

### Generated Question Paper
![Question Paper](screenshots/question_paper.png)

## GitHub Repository
[AI Question Bank Generator](https://github.com/Namratha-135/AI-Question-Bank-Generator)

## Future Enhancements
- User authentication.
- Store question bank history.
- Support additional document formats.
- Improve question quality evaluation.
