; ---- 10003170 ----
?_0233:
    sub esp, 28
    lea eax, [esp]
    push 28
    push eax
    push ?_0233
    call near [imp_VirtualQuery]
    mov ecx, dword [esp+20H]
    and ecx, 0FFH
    lea eax, [ecx-2H]
    cmp eax, 126
    ja ?_0237
    xor edx, edx
    mov dl, byte [?_0239+eax]
    jmp near [?_0238+edx*4]
?_0234: mov eax, dword [esp+14H]
    cmp eax, 2
    jz ?_0235
    cmp eax, 4
    jz ?_0235
    xor eax, eax
    add esp, 28
    ret
?_0235: mov eax, 1
    add esp, 28
    ret
?_0236: mov al, 1
    add esp, 28
    ret
