from setuptools import find_packages, setup

package_name = 'kasva_control'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Mustafa Eren BAŞOL',
    maintainer_email='merenbasol@gmail.com',
    description='Çizgi takibi, engelden kaçma ve görev yürütme düğümleri',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'line_follower = kasva_control.line_follower:main',
            'mission_runner = kasva_control.mission_runner:main',
            'obstacle_avoider = kasva_control.obstacle_avoider:main',
        ],
    },
)
