"""
精度服务单元测试模块

测试 PrecisionService 类的核心功能
"""
import pytest
from decimal import Decimal

import sys
sys.path.insert(0, '/app')

from services.precision_service import PrecisionService


class TestPrecisionService:
    """精度服务测试类"""
    
    def test_calibrate_price_core_functionality(self):
        """测试价格校准的核心功能"""
        """
        重点测试不同精度值下的价格校准效果，这是精度服务的核心功能。
        """
        # 创建精度服务实例
        precision_service = PrecisionService()
        
        # 测试不同精度值
        test_cases = [
            # (price, precision, expected)
            (Decimal("123.456789"), -1, "123.5"),  # 1位小数，四舍五入
            (Decimal("123.456789"), -2, "123.46"),  # 2位小数，四舍五入
            (Decimal("123.456789"), -3, "123.457"),  # 3位小数，四舍五入
            (Decimal("123.456789"), 0, "123"),  # 0位小数，取整
            (Decimal("123.999"), 0, "124"),  # 0位小数，四舍五入
            (Decimal("123.000"), -2, "123.00"),  # 整数，2位小数
            (Decimal("0.000123"), -5, "0.00012"),  # 小数值，5位小数
            (Decimal("123456.789012"), -4, "123456.7890"),  # 大数值，4位小数
        ]
        
        for price, precision, expected in test_cases:
            result = precision_service.calibrate_price(price, precision)
            assert result == expected, f"价格校准失败: price={price}, precision={precision}, expected={expected}, got={result}"
    
    def test_calibrate_price_none_values(self):
        """测试价格或精度为None时的校准"""
        # 创建精度服务实例
        precision_service = PrecisionService()
        
        # 测试不同的None组合
        test_cases = [
            # (price, precision, expected)
            (None, -2, None),  # 价格为None
            (Decimal("123.456"), None, "123.456"),  # 精度为None，不校准
            (None, None, None),  # 价格和精度都为None
        ]
        
        for price, precision, expected in test_cases:
            result = precision_service.calibrate_price(price, precision)
            assert result == expected, f"None值校准失败: price={price}, precision={precision}, expected={expected}, got={result}"
    
    def test_calibrate_price_boundary_cases(self):
        """测试价格校准的边界情况"""
        # 创建精度服务实例
        precision_service = PrecisionService()
        
        # 测试边界情况
        test_cases = [
            # (price, precision, expected)
            (Decimal("0"), -2, "0.00"),  # 零值
            (Decimal("0.00"), -2, "0.00"),  # 零值，已格式化
            (Decimal("0.5"), 0, "1"),  # 四舍五入到整数
            (Decimal("0.499"), 0, "0"),  # 四舍五入到整数
            (Decimal("999999.9995"), -3, "1000000.000"),  # 大数进位，四舍五入
        ]
        
        for price, precision, expected in test_cases:
            result = precision_service.calibrate_price(price, precision)
            assert result == expected, f"边界情况校准失败: price={price}, precision={precision}, expected={expected}, got={result}"
    
    def test_calibrate_price_different_rounding(self):
        """测试不同四舍五入情况"""
        # 创建精度服务实例
        precision_service = PrecisionService()
        
        # 测试不同的四舍五入情况
        test_cases = [
            (Decimal("123.454"), -2, "123.45"),  # 四舍
            (Decimal("123.455"), -2, "123.46"),  # 五入
            (Decimal("123.999"), -2, "124.00"),  # 进位
            (Decimal("0.00049"), -4, "0.0005"),  # 小数值进位
        ]
        
        for price, precision, expected in test_cases:
            result = precision_service.calibrate_price(price, precision)
            assert result == expected, f"四舍五入测试失败: price={price}, precision={precision}, expected={expected}, got={result}"
    
    def test_calibrate_price_integer_values(self):
        """测试整数价格的校准"""
        # 创建精度服务实例
        precision_service = PrecisionService()
        
        # 测试整数价格的校准
        test_cases = [
            (Decimal("123"), -1, "123.0"),  # 1位小数
            (Decimal("123"), -2, "123.00"),  # 2位小数
            (Decimal("123"), 0, "123"),  # 0位小数
            (Decimal("123456"), -3, "123456.000"),  # 大整数，3位小数
        ]
        
        for price, precision, expected in test_cases:
            result = precision_service.calibrate_price(price, precision)
            assert result == expected, f"整数价格校准失败: price={price}, precision={precision}, expected={expected}, got={result}"
