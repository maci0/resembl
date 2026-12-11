; ---- 10018278 ----
?_2795:
    xor eax, eax
    ret
    nop
?_2796:
    dd ?_2795
    dd ?_2779
    dd ?_2780
    dd ?_2781
    dd ?_2782
    dd ?_2783
    dd ?_2784
    dd ?_2785
    dd ?_2786
    dd ?_2787
    dd ?_2788
    dd ?_2789
    dd ?_2790
    dd ?_2791
    dd ?_2792
    dd ?_2794
    dd ?_2793
    dd ?_2795
?_2797: db 00H, 01H, 01H, 01H, 01H, 01H, 01H, 02H
    db 02H, 02H, 02H, 02H, 02H, 03H, 03H, 03H
    db 03H, 03H, 03H, 04H, 04H, 04H, 04H, 04H
    db 04H, 05H, 05H, 05H, 05H, 05H, 05H, 06H
    db 06H, 06H, 07H, 07H, 07H, 07H, 07H, 07H
    db 08H, 08H, 08H, 08H, 08H, 08H, 09H, 09H
    db 09H, 09H, 09H, 09H, 0AH, 0AH, 0AH, 0AH
    db 0AH, 0AH, 0BH, 0BH, 0BH, 0BH, 0BH, 0BH
    db 0CH, 0CH, 0CH, 0CH, 0CH, 0CH, 0DH, 0DH
    db 0DH, 0DH, 0DH, 0DH, 0EH, 0EH, 0EH, 0EH
    db 0EH, 0EH, 11H, 0FH, 0FH, 0FH, 0FH, 0FH
    db 0FH, 10H, 10H, 10H, 10H, 10H, 10H, 90H
    db 90H, 90H, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_2798: mov ecx, dword [esp+4H]
    xor eax, eax
    cmp ecx, 1
    jl ?_2799
    cmp ecx, 6
    jg ?_2799
    mov eax, 7
    sub eax, ecx
    ret
?_2799: cmp ecx, 7
    jl ?_2800
    cmp ecx, 12
    jg ?_2800
    mov eax, 13
    sub eax, ecx
    ret
?_2800: cmp ecx, 34
    jl ?_2801
    cmp ecx, 39
    jg ?_2801
    mov eax, 40
    sub eax, ecx
    ret
?_2801: cmp ecx, 40
    jl ?_2802
    cmp ecx, 45
    jg ?_2802
    mov eax, 46
    sub eax, ecx
    ret
?_2802: cmp ecx, 46
    jl ?_2803
    cmp ecx, 51
    jg ?_2803
    mov eax, 52
    sub eax, ecx
    ret
?_2803: cmp ecx, 58
    jl ?_2804
    cmp ecx, 63
    jg ?_2804
    mov eax, 64
    sub eax, ecx
    ret
?_2804: cmp ecx, 64
    jl ?_2805
    cmp ecx, 69
    jg ?_2805
    mov eax, 70
    sub eax, ecx
    ret
?_2805: cmp ecx, 70
    jl ?_2806
    cmp ecx, 75
    jg ?_2806
    mov eax, 76
    sub eax, ecx
    ret
?_2806: cmp ecx, 13
    jl ?_2807
    cmp ecx, 18
    jg ?_2807
    mov eax, 19
    sub eax, ecx
    ret
?_2807: cmp ecx, 52
    jl ?_2808
    cmp ecx, 57
    jg ?_2808
    mov eax, 58
    sub eax, ecx
    ret
?_2808: cmp ecx, 25
    jl ?_2809
    cmp ecx, 30
    jg ?_2809
    mov eax, 31
    sub eax, ecx
    ret
?_2809: cmp ecx, 19
    jl ?_2810
    cmp ecx, 24
    jg ?_2810
    mov eax, 25
    sub eax, ecx
    ret
?_2810: cmp ecx, 76
    jl ?_2811
    cmp ecx, 81
    jg ?_2811
    mov eax, 82
    sub eax, ecx
    ret
?_2811: cmp ecx, 89
    jl ?_2812
    cmp ecx, 94
    jg ?_2812
    mov eax, 95
    sub eax, ecx
    ret
?_2812: cmp ecx, 83
    jl ?_2813
    cmp ecx, 88
    jg ?_2813
    mov eax, 89
    sub eax, ecx
?_2813: ret
ALIGN 16
?_2814: push ebx
    mov bl, byte [esp+8H]
    test bl, bl
    jnz ?_2815
    push 42
    call ?_3022
    add esp, 4
    add al, 21
    pop ebx
    ret
?_2815: mov eax, dword [esp+8H]
    and eax, 0FFH
    mov dword [esp+8H], eax
    fild dword [esp+8H]
    fcomp dword [?_4933]
    fnstsw ax
    test ah, 01H
    mov eax, 11
    jz ?_2816
    mov eax, 6
?_2816: push eax
    call ?_3022
    add esp, 4
    add bl, al
    mov al, bl
    pop ebx
    ret
ALIGN 8
?_2817: mov edx, dword [esp+4H]
    xor ecx, ecx
    mov eax, ?_5634
?_2818:
    cmp word [eax-4H], -1
    jz ?_2819
    cmp dword [eax], edx
    jz ?_2820
?_2819: add eax, 540
    inc ecx
    cmp eax, ?_5658
    jl ?_2818
    xor eax, eax
    ret
