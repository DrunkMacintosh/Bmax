from __future__ import annotations

from typing import Any


def survey_recommendations(label: str) -> list[str]:
    if label == 'Normal':
        return [
            'Tiếp tục duy trì nhịp học hiện tại và nghỉ giải lao đều đặn.',
            'Ngủ đủ giấc và vận động nhẹ mỗi ngày.',
            'Theo dõi định kỳ để phát hiện sớm thay đổi bất thường.'
        ]
    if label == 'Stress level 1':
        return [
            'Giảm tải một phần các nhiệm vụ học tập trong ngày.',
            'Ưu tiên bài quan trọng trước, tránh dồn việc quá nhiều.',
            'Tăng thời gian nghỉ giữa các phiên học.'
        ]
    return [
        'Tạm thời giảm cường độ học và tránh thức khuya kéo dài.',
        'Trao đổi với phụ huynh, giáo viên hoặc người tin cậy.',
        'Nếu tình trạng kéo dài, nên tìm hỗ trợ chuyên môn phù hợp.'
    ]


def survey_analysis(label: str) -> tuple[str, str, str]:
    if label == 'Normal':
        return (
            'green', '😊',
            'Kết quả khảo sát cho thấy trạng thái hiện tại tương đối ổn định. Hệ thống chưa phát hiện dấu hiệu stress học đường rõ rệt.'
        )
    if label == 'Stress level 1':
        return (
            'yellow', '🙂',
            'Mô hình khảo sát ghi nhận một số dấu hiệu căng thẳng. Bạn nên điều chỉnh nhịp học và nghỉ ngơi sớm để tránh tăng áp lực.'
        )
    return (
        'red', '😟',
        'Mô hình khảo sát cho thấy mức áp lực cao. Bạn nên giảm tải việc học ngắn hạn và tìm hỗ trợ sớm nếu cảm giác căng thẳng kéo dài.'
    )


def emotion_analysis(label: str) -> str:
    if label == 'Happy':
        return 'Ảnh khuôn mặt cho thấy cảm xúc tích cực. Đây là tín hiệu thuận lợi khi kết hợp với kết quả khảo sát.'
    if label == 'Neutral':
        return 'Ảnh khuôn mặt thể hiện trạng thái trung tính. Cần kết hợp thêm với kết quả khảo sát để đánh giá đầy đủ hơn.'
    return 'Ảnh khuôn mặt cho thấy cảm xúc buồn hoặc thiếu năng lượng. Đây là tín hiệu cần chú ý khi kết hợp với kết quả khảo sát.'


def combine_rule(survey_label: str, image_label: str) -> dict[str, Any]:
    if survey_label == 'Normal' and image_label in ('Happy', 'Neutral'):
        return {
            'level': 'Mức I – Ổn định',
            'meaning': 'Trạng thái ổn định',
            'emoji': '😊',
            'color': 'emerald',
            'explanation': 'Kết quả khảo sát bình thường và ảnh không cho thấy dấu hiệu cảm xúc tiêu cực rõ rệt.',
            'recommendations': [
                'Duy trì kế hoạch học hiện tại.',
                'Tiếp tục ngủ nghỉ hợp lý và vận động đều đặn.',
                'Theo dõi định kỳ để phát hiện sớm thay đổi.'
            ]
        }
    if survey_label == 'Normal' and image_label == 'Sad':
        return {
            'level': 'Mức II – Cần chú ý',
            'meaning': 'Cần chú ý cảm xúc',
            'emoji': '🙂',
            'color': 'yellow',
            'explanation': 'Khảo sát chưa thấy stress rõ ràng nhưng ảnh thể hiện cảm xúc buồn, nên theo dõi thêm.',
            'recommendations': [
                'Giảm tải nhẹ nếu đang mệt.',
                'Nghỉ giữa giờ và ngủ đúng giờ.',
                'Chia sẻ với người thân nếu cảm xúc buồn lặp lại.'
            ]
        }
    if ((survey_label == 'Stress level 1' and image_label in ('Happy', 'Neutral')) or
            (survey_label == 'Stress level 2' and image_label == 'Neutral')):
        return {
            'level': 'Mức III – Có stress',
            'meaning': 'Có stress, cần điều chỉnh',
            'emoji': '😐',
            'color': 'orange',
            'explanation': 'Khảo sát đã cho thấy áp lực đáng kể, dù cảm xúc ảnh chưa biểu lộ buồn rõ ràng.',
            'recommendations': [
                'Giảm số việc học nặng trong cùng một ngày.',
                'Ưu tiên môn yếu hoặc việc quan trọng trước.',
                'Theo dõi lại sau vài ngày.'
            ]
        }
    if survey_label in ('Stress level 1', 'Stress level 2') and image_label == 'Sad':
        return {
            'level': 'Mức IV – Đáng lo ngại',
            'meaning': 'Nguy cơ cao, cần hỗ trợ sớm',
            'emoji': '😟',
            'color': 'red',
            'explanation': 'Cả khảo sát và ảnh đều cho thấy tín hiệu đáng lo ngại, cần hỗ trợ sớm.',
            'recommendations': [
                'Giảm ngay cường độ học tập trong ngắn hạn.',
                'Trao đổi với phụ huynh, giáo viên hoặc cố vấn học tập.',
                'Nếu cảm giác buồn chán kéo dài, nên tìm hỗ trợ chuyên môn.'
            ]
        }
    return {
        'level': 'Chưa xác định',
        'meaning': 'Đầu vào chưa hợp lệ',
        'emoji': '❔',
        'color': 'gray',
        'explanation': 'Cặp nhãn đầu vào chưa nằm trong bảng luật kết hợp.',
        'recommendations': ['Kiểm tra lại nhãn từ mô hình khảo sát và mô hình ảnh.']
    }
