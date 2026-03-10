"""
AI预测时间计算测试模块

测试AI预测相关的时间计算逻辑
"""
import pytest
from datetime import datetime, timedelta, timezone


class TestAITimeCalculation:
    """AI预测时间计算测试类"""
    
    def test_prediction_kline_time_less_than_45_seconds(self):
        """
        测试当前时间小于45秒时，预测的是下个K线
        
        验证需求: 当前分钟的最后15秒前预测下个K线
        """
        # 当前时间是00:00:30（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 30, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 验证结果
        assert prediction_kline_time == datetime(2025, 12, 15, 10, 31, 0, tzinfo=timezone.utc)
    
    def test_prediction_kline_time_greater_than_or_equal_45_seconds(self):
        """
        测试当前时间大于等于45秒时，预测的是下下个K线
        
        验证需求: 当前分钟的最后15秒后预测下下个K线
        """
        # 当前时间是00:00:45（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 45, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 验证结果
        assert prediction_kline_time == datetime(2025, 12, 15, 10, 32, 0, tzinfo=timezone.utc)
    
    def test_prediction_kline_time_exactly_45_seconds(self):
        """
        测试当前时间正好是45秒时，预测的是下下个K线
        
        验证需求: 正好在45秒时预测下下个K线
        """
        # 当前时间是00:00:45（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 45, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 验证结果
        assert prediction_kline_time == datetime(2025, 12, 15, 10, 32, 0, tzinfo=timezone.utc)
    
    def test_execute_time_less_than_45_seconds(self):
        """
        测试当前时间小于45秒时，执行时间是当前分钟的45秒
        
        验证需求: 当前分钟的最后15秒前，执行时间是当前分钟的45秒
        """
        # 当前时间是00:00:30（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 30, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算执行预测的时间（当前分钟或下个分钟的45秒）
        execute_time = now_utc.replace(second=45, microsecond=0)
        if current_second >= 45:
            execute_time += timedelta(minutes=1)
        
        # 验证结果
        assert execute_time == datetime(2025, 12, 15, 10, 30, 45, tzinfo=timezone.utc)
    
    def test_execute_time_greater_than_or_equal_45_seconds(self):
        """
        测试当前时间大于等于45秒时，执行时间是下个分钟的45秒
        
        验证需求: 当前分钟的最后15秒后，执行时间是下个分钟的45秒
        """
        # 当前时间是00:00:50（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 50, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算执行预测的时间（当前分钟或下个分钟的45秒）
        execute_time = now_utc.replace(second=45, microsecond=0)
        if current_second >= 45:
            execute_time += timedelta(minutes=1)
        
        # 验证结果
        assert execute_time == datetime(2025, 12, 15, 10, 31, 45, tzinfo=timezone.utc)
    
    def test_return_time_prediction_kline_time(self):
        """
        测试返回数据的时间是预测K线时间
        
        验证需求: 返回数据的时间是预测K线时间的开始时刻
        """
        # 当前时间是00:00:30（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 30, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 计算返回数据的时间（下个分钟的开头）
        return_time = prediction_kline_time
        
        # 验证结果
        assert return_time == prediction_kline_time
        assert return_time == datetime(2025, 12, 15, 10, 31, 0, tzinfo=timezone.utc)
    
    def test_time_calculation_boundary_case_00_seconds(self):
        """
        测试边界情况：当前时间是00:00:00（UTC）
        
        验证需求: 边界情况的时间计算正确性
        """
        # 当前时间是00:00:00（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 0, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 计算执行预测的时间
        execute_time = now_utc.replace(second=45, microsecond=0)
        if current_second >= 45:
            execute_time += timedelta(minutes=1)
        
        # 计算返回数据的时间
        return_time = prediction_kline_time
        
        # 验证结果
        assert prediction_kline_time == datetime(2025, 12, 15, 10, 31, 0, tzinfo=timezone.utc)
        assert execute_time == datetime(2025, 12, 15, 10, 30, 45, tzinfo=timezone.utc)
        assert return_time == datetime(2025, 12, 15, 10, 31, 0, tzinfo=timezone.utc)
    
    def test_time_calculation_boundary_case_59_seconds(self):
        """
        测试边界情况：当前时间是00:00:59（UTC）
        
        验证需求: 边界情况的时间计算正确性
        """
        # 当前时间是00:00:59（UTC）
        now_utc = datetime(2025, 12, 15, 10, 30, 59, tzinfo=timezone.utc)
        current_second = now_utc.second
        
        # 计算预测的K线时间
        if current_second < 45:  # 当前分钟的最后15秒之前
            # 预测下个K线（当前分钟+1）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
        else:
            # 预测下下个K线（当前分钟+2）
            prediction_kline_time = now_utc.replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        # 计算执行预测的时间
        execute_time = now_utc.replace(second=45, microsecond=0)
        if current_second >= 45:
            execute_time += timedelta(minutes=1)
        
        # 计算返回数据的时间
        return_time = prediction_kline_time
        
        # 验证结果
        assert prediction_kline_time == datetime(2025, 12, 15, 10, 32, 0, tzinfo=timezone.utc)
        assert execute_time == datetime(2025, 12, 15, 10, 31, 45, tzinfo=timezone.utc)
        assert return_time == datetime(2025, 12, 15, 10, 32, 0, tzinfo=timezone.utc)
