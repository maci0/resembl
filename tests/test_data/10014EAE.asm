; ---- 10014EAE ----
?_2308:
    mov eax, 1
    pop esi
    add esp, 128
    ret
    nop
?_2309:
    dd ?_2301
    dd ?_2302
    dd ?_2303
    dd ?_2304
    dd ?_2305
    dd ?_2306
    dd ?_2307
ALIGN 16
?_2310: mov eax, dword [?_5368]
    xor edx, edx
    test ax, ax
    push esi
    jz ?_2312
    mov esi, dword [esp+8H]
    mov ecx, ?_5368
?_2311: and eax, 0FFFFH
    cmp eax, esi
    jz ?_2313
    mov ax, word [ecx+46H]
    add ecx, 70
    inc edx
    test ax, ax
    jnz ?_2311
?_2312: xor eax, eax
    pop esi
    ret
