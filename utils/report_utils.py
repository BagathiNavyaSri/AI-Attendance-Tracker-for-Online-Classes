import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from datetime import datetime
import os

def generate_excel_report(attendance_records, filename=None):
    """Generate Excel report from attendance records"""
    if not filename:
        filename = f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    
    # Convert to DataFrame
    df = pd.DataFrame(attendance_records, columns=[
        'ID', 'Student ID', 'Student Name', 'Class', 'Timestamp', 
        'Marked By', 'Confidence', 'Screenshot'
    ])
    
    # Drop the ID column (first column)
    df = df.iloc[:, 1:]
    
    # Create Excel file
    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Attendance', index=False)
        
        # Get workbook and worksheet
        workbook = writer.book
        worksheet = writer.sheets['Attendance']
        
        # Adjust column widths
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width
    
    return filename

def generate_pdf_report(attendance_records, filename=None):
    """Generate PDF report from attendance records"""
    if not filename:
        filename = f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    
    # Create PDF document
    doc = SimpleDocTemplate(filename, pagesize=landscape(letter))
    elements = []
    
    # Add title
    styles = getSampleStyleSheet()
    title_style = styles['Title']
    title = Paragraph(f"Attendance Report - {datetime.now().strftime('%Y-%m-%d %H:%M')}", title_style)
    elements.append(title)
    elements.append(Spacer(1, 0.25 * inch))
    
    # Prepare data for table
    table_data = [['Student ID', 'Student Name', 'Class', 'Timestamp', 'Confidence']]
    
    for record in attendance_records:
        # record format: (id, student_id, student_name, class_name, timestamp, marked_by, confidence, screenshot)
        table_data.append([
            record[1],  # student_id
            record[2],  # student_name
            record[3],  # class_name
            record[4],  # timestamp
            f"{record[6]:.1f}%" if record[6] else "N/A"  # confidence
        ])
    
    # Create table
    table = Table(table_data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
    ]))
    
    elements.append(table)
    
    # Build PDF
    doc.build(elements)
    return filename

def get_attendance_summary(attendance_records):
    """Generate summary statistics from attendance records"""
    if not attendance_records:
        return {
            'total_records': 0,
            'unique_students': 0,
            'average_confidence': 0,
            'date_range': 'No records'
        }
    
    df = pd.DataFrame(attendance_records, columns=[
        'ID', 'Student ID', 'Student Name', 'Class', 'Timestamp', 
        'Marked By', 'Confidence', 'Screenshot'
    ])
    
    summary = {
        'total_records': len(df),
        'unique_students': df['Student ID'].nunique(),
        'average_confidence': df['Confidence'].mean() if df['Confidence'].notna().any() else 0,
        'date_range': f"{df['Timestamp'].min()} to {df['Timestamp'].max()}"
    }
    
    return summary