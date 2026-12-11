; ---- 10017A19 ----
?_2703:
    xor eax, eax
    ret
?_2704:
    dd ?_2698
    dd ?_2701
    dd ?_2696
    dd ?_2699
    dd ?_2697
    dd ?_2694
    dd ?_2695
    dd ?_2700
    dd ?_2702
    dd ?_2703
?_2705: db 00H, 01H, 00H, 02H, 02H, 00H, 03H, 04H
    db 02H, 09H, 05H, 05H, 05H, 04H, 00H, 09H
    db 09H, 04H, 06H, 04H, 04H, 04H, 07H, 07H
    db 07H, 07H, 09H, 09H, 04H, 01H, 04H, 04H
    db 08H, 90H, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_2706: mov edx, dword [esp+4H]
    push esi
    mov esi, dword [?_5690]
    xor eax, eax
    mov ecx, esi
?_2707: cmp byte [ecx], 0
    jz ?_2708
    cmp dword [ecx+1H], edx
    jz ?_2709
?_2708: inc eax
    add ecx, 169
    cmp eax, 256
    jl ?_2707
    pop esi
    xor eax, eax
    ret
