; ---- 1001B12F ----
?_3241:
    push ebp
    mov ebp, esp
    push ecx
    cmp dword [?_5589], 0
    push ebx
    jnz ?_3242
    mov eax, dword [ebp+8H]
    cmp eax, 97
    jl ?_3250
    cmp eax, 122
    jg ?_3250
    sub eax, 32
    jmp ?_3250
?_3242: mov ebx, dword [ebp+8H]
    cmp ebx, 256
    jge ?_3246
    cmp dword [?_5477], 1
    jle ?_3243
    push 2
    push ebx
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_3244
?_3243: mov eax, dword [?_5475]
    mov al, byte [eax+ebx*2]
    and eax, 02H
?_3244: test eax, eax
    jnz ?_3246
?_3245: mov eax, ebx
    jmp ?_3250
?_3246: mov edx, dword [?_5475]
    mov eax, ebx
    sar eax, 8
    movzx ecx, al
    test byte [edx+ecx*2+1H], 0FFFFFF80H
    jz ?_3247
    and byte [ebp+0AH], 00H
    mov byte [ebp+8H], al
    mov byte [ebp+9H], bl
    push 2
    jmp ?_3248
?_3247: and byte [ebp+9H], 00H
    mov byte [ebp+8H], bl
    push 1
?_3248: pop eax
    lea ecx, [ebp-4H]
    push 1
    push 0
    push 3
    push ecx
    push eax
    lea eax, [ebp+8H]
    push eax
    push 512
    push dword [?_5589]
    call ?_4050
    add esp, 32
    test eax, eax
    jz ?_3245
    cmp eax, 1
    jnz ?_3249
    movzx eax, byte [ebp-4H]
    jmp ?_3250
?_3249: movzx eax, byte [ebp-3H]
    movzx ecx, byte [ebp-4H]
    shl eax, 8
    or eax, ecx
?_3250: pop ebx
    leave
    ret
    int 3
    int 3
    int 3
    int 3
    int 3
?_3251: push ebp
    mov ebp, esp
    push edi
    push esi
    mov esi, dword [ebp+0CH]
    mov ecx, dword [ebp+10H]
    mov edi, dword [ebp+8H]
    mov eax, ecx
    mov edx, ecx
    add eax, esi
    cmp edi, esi
    jbe ?_3252
    cmp edi, eax
    jc ?_3274
?_3252: test edi, 3H
    jnz ?_3253
    shr ecx, 2
    and edx, 03H
    cmp ecx, 8
    jc ?_3255
    rep movsd
    jmp near [?_3269+edx*4]
?_3253: mov eax, edi
    mov edx, 3
    sub ecx, 4
    jc ?_3254
    and eax, 03H
    add ecx, eax
    jmp near [?_3256+eax*4]
?_3254: jmp near [?_3270+ecx*4]
ALIGN 4
?_3255:
    jmp near [?_3260+ecx*4]
ALIGN 4
    dd ?_3257
    dd ?_3258
    dd ?_3259
    db 23H, 0D1H, 8AH
?_3257: and edx, ecx
    mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    mov byte [edi+1H], al
    mov al, byte [esi+2H]
    shr ecx, 2
    mov byte [edi+2H], al
    add esi, 3
    add edi, 3
    cmp ecx, 8
    jc ?_3255
    rep movsd
    jmp near [?_3269+edx*4]
ALIGN 4
?_3258: and edx, ecx
    mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    shr ecx, 2
    mov byte [edi+1H], al
    add esi, 2
    add edi, 2
    cmp ecx, 8
    jc ?_3255
    rep movsd
    jmp near [?_3269+edx*4]
ALIGN 8
?_3259: and edx, ecx
    mov al, byte [esi]
    mov byte [edi], al
    inc esi
    shr ecx, 2
    inc edi
    cmp ecx, 8
    jc ?_3255
    rep movsd
    jmp near [?_3269+edx*4]
ALIGN 4
?_3260:
    dd ?_3268
    dd ?_3267
    dd ?_3266
    dd ?_3265
    dd ?_3264
    dd ?_3263
    dd ?_3262
    dd ?_3261
?_3261: mov eax, dword [esi+ecx*4-1CH]
    mov dword [edi+ecx*4-1CH], eax
?_3262: mov eax, dword [esi+ecx*4-18H]
    mov dword [edi+ecx*4-18H], eax
?_3263: mov eax, dword [esi+ecx*4-14H]
    mov dword [edi+ecx*4-14H], eax
?_3264: mov eax, dword [esi+ecx*4-10H]
    mov dword [edi+ecx*4-10H], eax
?_3265: mov eax, dword [esi+ecx*4-0CH]
    mov dword [edi+ecx*4-0CH], eax
?_3266: mov eax, dword [esi+ecx*4-8H]
    mov dword [edi+ecx*4-8H], eax
?_3267: mov eax, dword [esi+ecx*4-4H]
    mov dword [edi+ecx*4-4H], eax
    lea eax, [ecx*4]
    add esi, eax
    add edi, eax
?_3268: jmp near [?_3269+edx*4]
ALIGN 8
?_3269:
    dd ?_3270
    dd ?_3271
    dd ?_3272
    dd ?_3273
?_3270: mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3271: mov al, byte [esi]
    mov byte [edi], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 4
?_3272: mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    mov byte [edi+1H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3273: mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    mov byte [edi+1H], al
    mov al, byte [esi+2H]
    mov byte [edi+2H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3274: lea esi, [ecx+esi-4H]
    lea edi, [ecx+edi-4H]
    test edi, 3H
    jnz ?_3276
    shr ecx, 2
    and edx, 03H
    cmp ecx, 8
    jc ?_3275
    std
    rep movsd
    cld
    jmp near [?_3291+edx*4]
ALIGN 8
?_3275: neg ecx
    jmp near [?_3282+ecx*4]
ALIGN 4
?_3276: mov eax, edi
    mov edx, 3
    cmp ecx, 4
    jc ?_3277
    and eax, 03H
    sub ecx, eax
    jmp near [?_3278+eax*4]
?_3277:
    jmp near [?_3291+ecx*4]
ALIGN 4
    dd ?_3279
    dd ?_3280
    dd ?_3281
?_3279: mov al, byte [esi+3H]
    and edx, ecx
    mov byte [edi+3H], al
    dec esi
    shr ecx, 2
    dec edi
    cmp ecx, 8
    jc ?_3275
    std
    rep movsd
    cld
    jmp near [?_3291+edx*4]
ALIGN 8
?_3280: mov al, byte [esi+3H]
    and edx, ecx
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    shr ecx, 2
    mov byte [edi+2H], al
    sub esi, 2
    sub edi, 2
    cmp ecx, 8
    jc ?_3275
    std
    rep movsd
    cld
    jmp near [?_3291+edx*4]
ALIGN 8
?_3281: mov al, byte [esi+3H]
    and edx, ecx
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    mov byte [edi+2H], al
    mov al, byte [esi+1H]
    shr ecx, 2
    mov byte [edi+1H], al
    sub esi, 3
    sub edi, 3
    cmp ecx, 8
    jc ?_3275
    std
    rep movsd
    cld
    jmp near [?_3291+edx*4]
    db 8DH, 49H, 00H
    dd ?_3283
    dd ?_3284
    dd ?_3285
    dd ?_3286
    dd ?_3287
    dd ?_3288
    dd ?_3289
?_3282:
    dd ?_3290
?_3283: mov eax, dword [esi+ecx*4+1CH]
    mov dword [edi+ecx*4+1CH], eax
?_3284: mov eax, dword [esi+ecx*4+18H]
    mov dword [edi+ecx*4+18H], eax
?_3285: mov eax, dword [esi+ecx*4+14H]
    mov dword [edi+ecx*4+14H], eax
?_3286: mov eax, dword [esi+ecx*4+10H]
    mov dword [edi+ecx*4+10H], eax
?_3287: mov eax, dword [esi+ecx*4+0CH]
    mov dword [edi+ecx*4+0CH], eax
?_3288: mov eax, dword [esi+ecx*4+8H]
    mov dword [edi+ecx*4+8H], eax
?_3289: mov eax, dword [esi+ecx*4+4H]
    mov dword [edi+ecx*4+4H], eax
    lea eax, [ecx*4]
    add esi, eax
    add edi, eax
?_3290: jmp near [?_3291+edx*4]
ALIGN 8
?_3291:
    dd ?_3292
    dd ?_3293
    dd ?_3294
    dd ?_3295
?_3292: mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3293: mov al, byte [esi+3H]
    mov byte [edi+3H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3294: mov al, byte [esi+3H]
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    mov byte [edi+2H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 4
?_3295: mov al, byte [esi+3H]
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    mov byte [edi+2H], al
    mov al, byte [esi+1H]
    mov byte [edi+1H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
