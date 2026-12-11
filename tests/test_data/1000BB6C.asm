; ---- 1000BB6C ----
?_1255:
    mov eax, dword [esp+10H]
    cmp eax, ebp
    jz ?_1256
    push 42
    push eax
    lea edx, [esp+1CH]
    push ?_5243
    push edx
    call ?_3039
    lea eax, [esp+24H]
    push 1
    push eax
    push 3708
    push ?_5244
    call ?_0267
    add esp, 32
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
