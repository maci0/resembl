; ---- 10014818 ----
?_2252:
    xor edi, edi
    xor edx, edx
    mov ecx, ?_5761
?_2253: mov eax, dword [ecx]
    test al, 01H
    jz ?_2254
    test ah, 02H
    jz ?_2254
    test ah, 20H
    jnz ?_2254
    inc edx
?_2254: add ecx, 2507364
    cmp ecx, ?_5770
    jl ?_2253
    cmp edx, dword [?_5774]
    jl ?_2257
    push 1
    push ?_5366
    push 689
    push ?_5358
    call ?_0267
    mov eax, dword [esp+148H]
    push eax
    push ebx
    mov byte [eax], 2
    call ?_1110
    add esp, 24
    cmp eax, -1
    jnz ?_2256
?_2255: pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 288
    ret
?_2256: push ebx
    call ?_1064
    add esp, 4
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 288
    ret
