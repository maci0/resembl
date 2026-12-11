; ---- 1000BDE3 ----
?_1269:
    xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1270: mov eax, dword [esp+4H]
    sub esp, 8
    lea edx, [esp]
    mov ecx, dword [eax+8H]
    push ebx
    push ebp
    xor ebx, ebx
    push ecx
    push ebx
    push ebx
    push edx
    call ?_2425
    mov eax, dword [esp+18H]
    add esp, 16
    cmp eax, ebx
    jnz ?_1271
    push 1
    push ?_5250
    push 1097
    jmp ?_1277
?_1271: xor ecx, ecx
    mov edx, dword [?_5668]
    mov cl, byte [eax]
    add edx, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edx+eax*4], 30
    jz ?_1272
    push 1
    push ?_5249
    push 1105
    jmp ?_1277
?_1272: xor ebp, ebp
    mov eax, ?_5632
?_1273:
    cmp word [eax], -1
    jz ?_1274
    add eax, 540
    inc ebp
    cmp eax, ?_5656
    jl ?_1273
?_1274: cmp ebp, 768
    jnz ?_1278
    xor ebp, ebp
    mov eax, ?_5633
?_1275: cmp byte [eax], 15
    jz ?_1276
    add eax, 540
    inc ebp
    cmp eax, ?_5657
    jl ?_1275
?_1276: cmp ebp, 768
    jnz ?_1278
    push 1
    push ?_5248
    push 1117
?_1277: push ?_5247
    call ?_0267
    add esp, 16
    mov eax, 65535
    pop ebp
    pop ebx
    add esp, 8
    ret
