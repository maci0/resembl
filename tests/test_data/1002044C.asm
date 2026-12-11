; ---- 1002044C ----
?_4226:
    push ebp
    mov ebp, esp
    sub esp, 28
    mov ecx, dword [ebp+0CH]
    push ebx
    xor ebx, ebx
    push esi
    test cl, 0FFFFFF80H
    push edi
    mov dword [ebp-1CH], 12
    mov dword [ebp-18H], ebx
    jz ?_4227
    mov dword [ebp-14H], ebx
    mov byte [ebp-1H], 16
    jmp ?_4228
?_4227: and byte [ebp-1H], 00H
    mov dword [ebp-14H], 1
?_4228: mov eax, 32768
    test eax, ecx
    jnz ?_4230
    test ch, 40H
    jnz ?_4229
    cmp dword [?_5625], eax
    jz ?_4230
?_4229: or byte [ebp-1H], 0FFFFFF80H
?_4230: push 3
    mov eax, ecx
    pop esi
    and eax, esi
    sub eax, ebx
    jz ?_4232
    dec eax
    jz ?_4231
    dec eax
    jne ?_4241
    mov dword [ebp-0CH], -1073741824
    jmp ?_4233
?_4231: mov dword [ebp-0CH], 1073741824
    jmp ?_4233
?_4232: mov dword [ebp-0CH], -2147483648
?_4233: mov eax, dword [ebp+10H]
    cmp eax, 16
    jz ?_4236
    cmp eax, 32
    jz ?_4235
    cmp eax, 48
    jz ?_4234
    cmp eax, 64
    jnz ?_4241
    mov dword [ebp-10H], esi
    jmp ?_4237
?_4234: mov dword [ebp-10H], 2
    jmp ?_4237
?_4235: mov dword [ebp-10H], 1
    jmp ?_4237
?_4236: mov dword [ebp-10H], ebx
?_4237: mov edx, 1792
    mov eax, 1024
    and ecx, edx
    mov edi, 256
    cmp ecx, eax
    jg ?_4240
    jz ?_4239
    cmp ecx, ebx
    jz ?_4239
    cmp ecx, edi
    jz ?_4238
    cmp ecx, 512
    jz ?_4242
    cmp ecx, 768
    jnz ?_4241
    mov dword [ebp-8H], 2
    jmp ?_4244
?_4238: mov dword [ebp-8H], 4
    jmp ?_4244
?_4239: mov dword [ebp-8H], esi
    jmp ?_4244
?_4240: cmp ecx, 1280
    jz ?_4243
    cmp ecx, 1536
    jz ?_4242
    cmp ecx, edx
    jz ?_4243
?_4241: call ?_3107
    mov dword [eax], 22
    call ?_3108
    mov dword [eax], ebx
    or eax, 0FFFFFFFFH
    jmp ?_4262
?_4242: mov dword [ebp-8H], 5
    jmp ?_4244
?_4243: mov dword [ebp-8H], 1
?_4244: mov eax, dword [ebp+0CH]
    mov esi, 128
    test edi, eax
    jz ?_4245
    mov ecx, dword [?_5557]
    not ecx
    and ecx, dword [ebp+14H]
    test cl, 0FFFFFF80H
    jnz ?_4245
    push 1
    pop esi
?_4245: test al, 40H
    jz ?_4246
    or esi, 4000000H
    or byte [ebp-0AH], 01H
?_4246: test ah, 10H
    jz ?_4247
    or esi, edi
?_4247: test al, 20H
    jz ?_4248
    or esi, 8000000H
    jmp ?_4249
?_4248: test al, 10H
    jz ?_4249
    or esi, 10000000H
?_4249: call ?_4192
    mov ebx, eax
    or edi, 0FFFFFFFFH
    cmp ebx, edi
    jnz ?_4250
    call ?_3107
    mov dword [eax], 24
    call ?_3108
    and dword [eax], 00H
    mov eax, edi
    jmp ?_4262
?_4250: push 0
    push esi
    push dword [ebp-8H]
    lea eax, [ebp-1CH]
    push eax
    push dword [ebp-10H]
    push dword [ebp-0CH]
    push dword [ebp+8H]
    call near [imp_CreateFileA]
    mov esi, eax
    cmp esi, edi
    jnz ?_4252
?_4251: call near [imp_GetLastError]
    push eax
    call ?_3102
    pop ecx
    mov esi, edi
    jmp ?_4261
?_4252: push esi
    call near [imp_GetFileType]
    test eax, eax
    jnz ?_4253
    push esi
    call near [imp_CloseHandle]
    jmp ?_4251
?_4253: cmp eax, 2
    jnz ?_4254
    or byte [ebp-1H], 40H
    jmp ?_4255
?_4254: cmp eax, 3
    jnz ?_4255
    or byte [ebp-1H], 08H
?_4255: push esi
    push ebx
    call ?_4204
    mov eax, ebx
    pop ecx
    sar eax, 5
    pop ecx
    mov cl, byte [ebp-1H]
    lea edi, [?_5809+eax*4]
    mov eax, ebx
    or cl, 01H
    and eax, 1FH
    mov byte [ebp+0BH], cl
    lea esi, [eax+eax*8]
    mov eax, dword [edi]
    shl esi, 2
    and byte [ebp+0BH], 48H
    mov byte [eax+esi+4H], cl
    jnz ?_4259
    test cl, 0FFFFFF80H
    jz ?_4259
    test byte [ebp+0CH], 02H
    jz ?_4259
    push 2
    push -1
    push ebx
    call ?_3577
    add esp, 12
    cmp eax, -1
    mov dword [ebp-10H], eax
    jnz ?_4257
    call ?_3108
    cmp dword [eax], 131
    jz ?_4259
?_4256: push ebx
    call ?_3374
    pop ecx
    or esi, 0FFFFFFFFH
    jmp ?_4261
?_4257: and byte [ebp+13H], 00H
    lea eax, [ebp+13H]
    push 1
    push eax
    push ebx
    call ?_3966
    add esp, 12
    test eax, eax
    jnz ?_4258
    cmp byte [ebp+13H], 26
    jnz ?_4258
    push dword [ebp-10H]
    push ebx
    call ?_4583
    pop ecx
    cmp eax, -1
    pop ecx
    jz ?_4256
?_4258: push 0
    push 0
    push ebx
    call ?_3577
    add esp, 12
    cmp eax, -1
    jz ?_4256
?_4259: cmp byte [ebp+0BH], 0
    jnz ?_4260
    test byte [ebp+0CH], 08H
    jz ?_4260
    mov eax, dword [edi]
    or byte [eax+esi+4H], 20H
    lea eax, [eax+esi+4H]
?_4260: mov esi, ebx
?_4261: push ebx
    call ?_4223
    pop ecx
    mov eax, esi
?_4262: pop edi
    pop esi
    pop ebx
    leave
    ret
