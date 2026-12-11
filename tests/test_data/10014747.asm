; ---- 10014747 ----
?_2243:
    test ecx, ecx
    mov dword [esi+264210H], ecx
    jz ?_2244
    or ah, 08H
    jmp ?_2245
?_2244: and ah, 0FFFFFFF7H
?_2245: mov dword [esi], eax
    mov esi, ?_5761
?_2246: mov eax, dword [esi]
    test al, 01H
    jz ?_2247
    test ah, 02H
    jz ?_2247
    push edi
    push esi
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_2248
?_2247: add esi, 2507364
    cmp esi, ?_5770
    jl ?_2246
    push 1
    push ?_5360
    push 652
    push ?_5358
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    ret
