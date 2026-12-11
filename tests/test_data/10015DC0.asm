; ---- 10015DC0 ----
?_2414:
    mov edx, dword [esp+4H]
    push esi
    mov esi, dword [?_5669]
    xor eax, eax
    mov ecx, esi
?_2415: cmp word [ecx], 0
    jz ?_2416
    cmp dword [ecx+2H], edx
    jz ?_2417
?_2416: inc eax
    add ecx, 67
    cmp eax, 20488
    jl ?_2415
    xor eax, eax
    pop esi
    ret
