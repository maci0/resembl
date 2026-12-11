; ---- 10020D97 ----
?_4327:
    push ebp
    mov ebp, esp
    cmp dword [ebp+0CH], 1
    push ebx
    mov ebx, dword [ebp+10H]
    push esi
    jne ?_4334
    mov eax, dword [ebp+14H]
    mov dword [ebp+10H], ebx
    and dword [ebp+10H], 03H
    mov esi, eax
    jnz ?_4328
    shl esi, 2
    mov eax, dword [?_5493+esi]
    jmp ?_4329
?_4328: shl esi, 2
    mov eax, dword [?_5495+esi]
?_4329: mov edx, ebx
    lea ecx, [eax+1H]
    imul edx, edx, 365
    lea eax, [ebx-1H]
    push edi
    sar eax, 2
    mov edi, ecx
    push 7
    add edi, eax
    lea eax, [edx+edi-63DBH]
    pop edi
    cdq
    idiv edi
    mov eax, dword [ebp+18H]
    pop edi
    cmp edx, dword [ebp+1CH]
    jg ?_4330
    imul eax, eax, 7
    sub eax, edx
    add eax, dword [ebp+1CH]
    lea ecx, [ecx+eax-7H]
    jmp ?_4331
?_4330: imul eax, eax, 7
    sub eax, edx
    add eax, dword [ebp+1CH]
    add ecx, eax
?_4331: cmp dword [ebp+18H], 5
    jnz ?_4337
    cmp dword [ebp+10H], 0
    jnz ?_4332
    mov esi, dword [?_5494+esi]
    jmp ?_4333
?_4332: mov esi, dword [?_5496+esi]
?_4333: cmp ecx, esi
    jle ?_4337
    sub ecx, 7
    jmp ?_4337
?_4334: mov eax, dword [ebp+14H]
    test bl, 03H
    jnz ?_4335
    mov ecx, dword [?_5493+eax*4]
    jmp ?_4336
?_4335: mov ecx, dword [?_5495+eax*4]
?_4336: add ecx, dword [ebp+20H]
?_4337: cmp dword [ebp+8H], 1
    jnz ?_4338
    mov eax, dword [ebp+24H]
    mov dword [?_5489], ecx
    imul eax, eax, 60
    add eax, dword [ebp+28H]
    mov dword [?_5488], ebx
    imul eax, eax, 60
    add eax, dword [ebp+2CH]
    imul eax, eax, 1000
    add eax, dword [ebp+30H]
    mov dword [?_5490], eax
    jmp ?_4342
?_4338: mov eax, dword [ebp+24H]
    mov dword [?_5492], ecx
    imul eax, eax, 60
    add eax, dword [ebp+28H]
    imul eax, eax, 60
    add eax, dword [?_5483]
    add eax, dword [ebp+2CH]
    imul eax, eax, 1000
    add eax, dword [ebp+30H]
    mov dword [?_5493], eax
    jns ?_4339
    add eax, 86400000
    dec ecx
    mov dword [?_5493], eax
    jmp ?_4340
?_4339: mov edx, 86400000
    cmp eax, edx
    jl ?_4341
    sub eax, edx
    inc ecx
    mov dword [?_5493], eax
?_4340: mov dword [?_5492], ecx
?_4341: mov dword [?_5491], ebx
?_4342: pop esi
    pop ebx
    pop ebp
    ret
