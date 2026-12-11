; ---- 1001BB4C ----
?_3364:
    call ?_3177
    cmp byte [?_5569], 0
    jz ?_3365
    jmp ?_4187
?_3365: ret
?_3366: mov eax, dword [esp+4H]
    mov ecx, ?_5446
    cmp eax, ecx
    jc ?_3367
    cmp eax, ?_5451
    ja ?_3367
    sub eax, ecx
    sar eax, 5
    add eax, 28
    push eax
    call ?_3610
    pop ecx
    ret
?_3367: add eax, 32
    push eax
    call near [imp_EnterCriticalSection]
    ret
?_3368: mov eax, dword [esp+4H]
    cmp eax, 20
    jge ?_3369
    add eax, 28
    push eax
    call ?_3610
    pop ecx
    ret
?_3369: mov eax, dword [esp+8H]
    add eax, 32
    push eax
    call near [imp_EnterCriticalSection]
    ret
?_3370: mov eax, dword [esp+4H]
    mov ecx, ?_5446
    cmp eax, ecx
    jc ?_3371
    cmp eax, ?_5451
    ja ?_3371
    sub eax, ecx
    sar eax, 5
    add eax, 28
    push eax
    call ?_3615
    pop ecx
    ret
?_3371: add eax, 32
    push eax
    call near [imp_LeaveCriticalSection]
    ret
?_3372: mov eax, dword [esp+4H]
    cmp eax, 20
    jge ?_3373
    add eax, 28
    push eax
    call ?_3615
    pop ecx
    ret
?_3373: mov eax, dword [esp+8H]
    add eax, 32
    push eax
    call near [imp_LeaveCriticalSection]
    ret
?_3374: push esi
    mov esi, dword [esp+8H]
    cmp esi, dword [?_5811]
    jnc ?_3375
    mov ecx, esi
    mov eax, esi
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    test byte [ecx+eax*4+4H], 01H
    jz ?_3375
    push edi
    push esi
    call ?_4220
    push esi
    call ?_3376
    push esi
    mov edi, eax
    call ?_4223
    add esp, 12
    mov eax, edi
    pop edi
    pop esi
    ret
?_3375: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_3376: push esi
    mov esi, dword [esp+8H]
    push edi
    push esi
    call ?_4218
    cmp eax, -1
    pop ecx
    jz ?_3379
    cmp esi, 1
    jz ?_3377
    cmp esi, 2
    jnz ?_3378
?_3377: push 2
    call ?_4218
    push 1
    mov edi, eax
    call ?_4218
    pop ecx
    cmp eax, edi
    pop ecx
    jz ?_3379
?_3378: push esi
    call ?_4218
    pop ecx
    push eax
    call near [imp_CloseHandle]
    test eax, eax
    jnz ?_3379
    call near [imp_GetLastError]
    mov edi, eax
    jmp ?_3380
?_3379: xor edi, edi
?_3380: push esi
    call ?_4211
    mov eax, esi
    and esi, 1FH
    sar eax, 5
    pop ecx
    mov eax, dword [?_5809+eax*4]
    lea ecx, [esi+esi*8]
    and byte [eax+ecx*4+4H], 00H
    test edi, edi
    jz ?_3381
    push edi
    call ?_3102
    pop ecx
    or eax, 0FFFFFFFFH
    jmp ?_3382
?_3381: xor eax, eax
?_3382: pop edi
    pop esi
    ret
?_3383: push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+0CH]
    test al, 0FFFFFF83H
    jz ?_3384
    test al, 08H
    jz ?_3384
    push dword [esi+8H]
    call ?_3158
    and word [esi+0CH], 0FBF7H
    xor eax, eax
    pop ecx
    mov dword [esi], eax
    mov dword [esi+8H], eax
    mov dword [esi+4H], eax
?_3384: pop esi
    ret
?_3385: push esi
    mov esi, dword [esp+8H]
    push dword [esi+10H]
    call ?_4224
    test eax, eax
    pop ecx
    jz ?_3390
    cmp esi, ?_5448
    jnz ?_3386
    xor eax, eax
    jmp ?_3387
?_3386: cmp esi, ?_5449
    jnz ?_3390
    push 1
    pop eax
?_3387: inc dword [?_5577]
    test word [esi+0CH], 10CH
    jnz ?_3390
    cmp dword [?_5578+eax*4], 0
    push ebx
    push edi
    lea edi, [?_5578+eax*4]
    mov ebx, 4096
    jnz ?_3388
    push ebx
    call ?_3109
    test eax, eax
    pop ecx
    mov dword [edi], eax
    jnz ?_3388
    lea eax, [esi+14H]
    push 2
    mov dword [esi+8H], eax
    mov dword [esi], eax
    pop eax
    mov dword [esi+18H], eax
    mov dword [esi+4H], eax
    jmp ?_3389
?_3388: mov edi, dword [edi]
    mov dword [esi+18H], ebx
    mov dword [esi+8H], edi
    mov dword [esi], edi
    mov dword [esi+4H], ebx
?_3389:
    or word [esi+0CH], 1102H
    push 1
    pop eax
    pop edi
    pop ebx
    pop esi
    ret
?_3390: xor eax, eax
    pop esi
    ret
?_3391: cmp dword [esp+4H], 0
    push esi
    jz ?_3392
    mov esi, dword [esp+0CH]
    test byte [esi+0DH], 10H
    jz ?_3392
    push esi
    call ?_3174
    and byte [esi+0DH], 0FFFFFFEEH
    and dword [esi+18H], 00H
    and dword [esi], 00H
    and dword [esi+8H], 00H
    pop ecx
?_3392: pop esi
    ret
ALIGN 16
?_3393: mov ecx, dword [esp+4H]
    test ecx, 3H
    jz ?_3395
?_3394: mov al, byte [ecx]
    inc ecx
    test al, al
    jz ?_3396
    test ecx, 3H
    jnz ?_3394
    add eax, 0
?_3395: mov eax, dword [ecx]
    mov edx, 2130640639
    add edx, eax
    xor eax, 0FFFFFFFFH
    xor eax, edx
    add ecx, 4
    test eax, 81010100H
    jz ?_3395
    mov eax, dword [ecx-4H]
    test al, al
    jz ?_3399
    test ah, ah
    jz ?_3398
    test eax, 0FF0000H
    jz ?_3397
    test eax, 0FF000000H
    jz ?_3396
    jmp ?_3395
?_3396: lea eax, [ecx-1H]
    mov ecx, dword [esp+4H]
    sub eax, ecx
    ret
?_3397: lea eax, [ecx-2H]
    mov ecx, dword [esp+4H]
    sub eax, ecx
    ret
?_3398: lea eax, [ecx-3H]
    mov ecx, dword [esp+4H]
    sub eax, ecx
    ret
?_3399: lea eax, [ecx-4H]
    mov ecx, dword [esp+4H]
    sub eax, ecx
    ret
?_3400: push ebp
    mov ebp, esp
    push ecx
    push ecx
    push ebx
    push esi
    mov esi, dword [?_5584]
    push edi
    mov edi, dword [ebp+0CH]
    xor ebx, ebx
    mov dword [ebp-8H], ebx
    mov dword [ebp-4H], ebx
    mov al, byte [edi]
    cmp al, 97
    jz ?_3402
    cmp al, 114
    jz ?_3401
    cmp al, 119
    jne ?_3417
    mov ecx, 769
    jmp ?_3403
?_3401: xor ecx, ecx
    or esi, 01H
    jmp ?_3404
?_3402: mov ecx, 265
?_3403: or esi, 02H
?_3404: push 1
    pop edx
?_3405: mov al, byte [edi+1H]
    inc edi
    cmp al, bl
    je ?_3416
    cmp edx, ebx
    je ?_3416
    movsx eax, al
    cmp eax, 84
    jg ?_3410
    jz ?_3409
    sub eax, 43
    jz ?_3408
    sub eax, 25
    jz ?_3407
    sub eax, 14
    jz ?_3406
    dec eax
    jne ?_3414
    cmp dword [ebp-4H], ebx
    jne ?_3414
    mov dword [ebp-4H], 1
    or ecx, 20H
    jmp ?_3405
?_3406: cmp dword [ebp-4H], ebx
    jne ?_3414
    mov dword [ebp-4H], 1
    or ecx, 10H
    jmp ?_3405
?_3407: test cl, 40H
    jnz ?_3414
    or ecx, 40H
    jmp ?_3405
?_3408: test cl, 02H
    jnz ?_3414
    and ecx, 0FFFFFFFEH
    and esi, 0FFFFFFFCH
    or ecx, 02H
    or esi, 80H
    jmp ?_3405
?_3409: mov eax, 4096
    test eax, ecx
    jnz ?_3414
    or ecx, eax
    jmp ?_3405
?_3410: sub eax, 98
    jz ?_3413
    dec eax
    jz ?_3412
    sub eax, 11
    jz ?_3411
    sub eax, 6
    jnz ?_3414
    test ch, 0FFFFFFC0H
    jnz ?_3414
    or ch, 40H
    jmp ?_3405
?_3411: cmp dword [ebp-8H], ebx
    jnz ?_3414
    mov dword [ebp-8H], 1
    and esi, 0FFFFBFFFH
    jmp ?_3405
?_3412: cmp dword [ebp-8H], ebx
    jnz ?_3414
    mov dword [ebp-8H], 1
    or esi, 4000H
    jmp ?_3405
?_3413: test ch, 0FFFFFFC0H
    jz ?_3415
?_3414: xor edx, edx
    jmp ?_3405
?_3415: or ch, 0FFFFFF80H
    jmp ?_3405
?_3416: push 420
    push dword [ebp+10H]
    push ecx
    push dword [ebp+8H]
    call ?_4226
    mov ecx, eax
    add esp, 16
    cmp ecx, ebx
    jge ?_3418
?_3417: xor eax, eax
    jmp ?_3419
?_3418: mov eax, dword [ebp+14H]
    inc dword [?_5577]
    mov dword [eax+0CH], esi
    mov dword [eax+4H], ebx
    mov dword [eax], ebx
    mov dword [eax+8H], ebx
    mov dword [eax+1CH], ebx
    mov dword [eax+10H], ecx
?_3419: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3420: push ebx
    push esi
    push edi
    push 2
    xor ebx, ebx
    xor edi, edi
    call ?_3610
    xor esi, esi
    cmp dword [?_5814], ebx
    pop ecx
    jle ?_3426
?_3421: mov eax, dword [?_5812]
    mov eax, dword [eax+esi*4]
    cmp eax, ebx
    jz ?_3424
    test byte [eax+0CH], 0FFFFFF83H
    jnz ?_3422
    push eax
    push esi
    call ?_3368
    pop ecx
    pop ecx
    mov ecx, dword [?_5812]
    mov eax, dword [ecx+esi*4]
    test byte [eax+0CH], 0FFFFFF83H
    jz ?_3423
    push eax
    push esi
    call ?_3372
    pop ecx
    pop ecx
?_3422: inc esi
    cmp esi, dword [?_5814]
    jl ?_3421
    jmp ?_3426
?_3423: mov edi, dword [ecx+esi*4]
    jmp ?_3425
?_3424: push 56
    shl esi, 2
    call ?_3109
    pop ecx
    mov ecx, dword [?_5812]
    mov dword [esi+ecx], eax
    mov eax, dword [?_5812]
    mov eax, dword [esi+eax]
    cmp eax, ebx
    jz ?_3426
    add eax, 32
    push eax
    call near [imp_InitializeCriticalSection]
    mov eax, dword [?_5812]
    mov eax, dword [esi+eax]
    add eax, 32
    push eax
    call near [imp_EnterCriticalSection]
    mov eax, dword [?_5812]
    mov edi, dword [esi+eax]
?_3425: cmp edi, ebx
    jz ?_3426
    or dword [edi+10H], 0FFFFFFFFH
    mov dword [edi+4H], ebx
    mov dword [edi+0CH], ebx
    mov dword [edi+8H], ebx
    mov dword [edi], ebx
    mov dword [edi+1CH], ebx
?_3426: push 2
    call ?_3615
    pop ecx
    mov eax, edi
    pop edi
    pop esi
    pop ebx
    ret
?_3427: push ebp
    mov ebp, esp
    push ebx
    push esi
    mov esi, dword [ebp+0CH]
    mov eax, dword [esi+0CH]
    mov ebx, dword [esi+10H]
    test al, 0FFFFFF82H
    je ?_3439
    test al, 40H
    jne ?_3439
    test al, 01H
    jz ?_3428
    and dword [esi+4H], 00H
    test al, 10H
    je ?_3439
    mov ecx, dword [esi+8H]
    and al, 0FFFFFFFEH
    mov dword [esi], ecx
    mov dword [esi+0CH], eax
?_3428: mov eax, dword [esi+0CH]
    and dword [esi+4H], 00H
    and dword [ebp+0CH], 00H
    and al, 0FFFFFFEFH
    or al, 02H
    test ax, 10CH
    mov dword [esi+0CH], eax
    jnz ?_3431
    cmp esi, ?_5448
    jz ?_3429
    cmp esi, ?_5449
    jnz ?_3430
?_3429: push ebx
    call ?_4224
    test eax, eax
    pop ecx
    jnz ?_3431
?_3430: push esi
    call ?_4263
    pop ecx
?_3431:
    test word [esi+0CH], 108H
    push edi
    jz ?_3436
    mov eax, dword [esi+8H]
    mov edi, dword [esi]
    sub edi, eax
    lea ecx, [eax+1H]
    mov dword [esi], ecx
    mov ecx, dword [esi+18H]
    dec ecx
    test edi, edi
    mov dword [esi+4H], ecx
    jle ?_3432
    push edi
    push eax
    push ebx
    call ?_3888
    add esp, 12
    mov dword [ebp+0CH], eax
    jmp ?_3435
?_3432: cmp ebx, -1
    jz ?_3433
    mov ecx, ebx
    mov eax, ebx
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    lea eax, [ecx+eax*4]
    jmp ?_3434
?_3433: mov eax, ?_5455
?_3434: test byte [eax+4H], 20H
    jz ?_3435
    push 2
    push 0
    push ebx
    call ?_3575
    add esp, 12
?_3435: mov eax, dword [esi+8H]
    mov cl, byte [ebp+8H]
    mov byte [eax], cl
    jmp ?_3437
?_3436: push 1
    lea eax, [ebp+8H]
    pop edi
    push edi
    push eax
    push ebx
    call ?_3888
    add esp, 12
    mov dword [ebp+0CH], eax
?_3437: cmp dword [ebp+0CH], edi
    pop edi
    jz ?_3438
    or dword [esi+0CH], 20H
    jmp ?_3440
?_3438: mov eax, dword [ebp+8H]
    and eax, 0FFH
    jmp ?_3441
?_3439: or al, 20H
    mov dword [esi+0CH], eax
?_3440: or eax, 0FFFFFFFFH
?_3441: pop esi
    pop ebx
    pop ebp
    ret
?_3442: push ebp
    mov ebp, esp
    sub esp, 584
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+0CH]
    xor esi, esi
    mov bl, byte [edi]
    inc edi
    test bl, bl
    mov dword [ebp-0CH], esi
    mov dword [ebp-14H], esi
    mov dword [ebp+0CH], edi
    je ?_3533
    mov ecx, dword [ebp-10H]
    xor edx, edx
    jmp ?_3444
?_3443: mov ecx, dword [ebp-10H]
    mov esi, dword [ebp-30H]
    xor edx, edx
?_3444: cmp dword [ebp-14H], edx
    jl ?_3533
    cmp bl, 32
    jl ?_3445
    cmp bl, 120
    jg ?_3445
    movsx eax, bl
    mov al, byte [?_4954+eax]
    and eax, 0FH
    jmp ?_3446
?_3445: xor eax, eax
?_3446: movsx eax, byte [?_4956+esi+eax*8]
    sar eax, 4
    cmp eax, 7
    mov dword [ebp-30H], eax
    ja ?_3532
    jmp near [?_3534+eax*4]
?_3447: or dword [ebp-10H], 0FFFFFFFFH
    mov dword [ebp-34H], edx
    mov dword [ebp-28H], edx
    mov dword [ebp-20H], edx
    mov dword [ebp-1CH], edx
    mov dword [ebp-4H], edx
    mov dword [ebp-24H], edx
    jmp ?_3532
?_3448: movsx eax, bl
    sub eax, 32
    jz ?_3452
    sub eax, 3
    jz ?_3451
    sub eax, 8
    jz ?_3450
    dec eax
    dec eax
    jz ?_3449
    sub eax, 3
    jne ?_3532
    or dword [ebp-4H], 08H
    jmp ?_3532
?_3449: or dword [ebp-4H], 04H
    jmp ?_3532
?_3450: or dword [ebp-4H], 01H
    jmp ?_3532
?_3451: or byte [ebp-4H], 0FFFFFF80H
    jmp ?_3532
?_3452: or dword [ebp-4H], 02H
    jmp ?_3532
?_3453: cmp bl, 42
    jnz ?_3455
    lea eax, [ebp+10H]
    push eax
    call ?_3545
    test eax, eax
    pop ecx
    mov dword [ebp-20H], eax
    jge ?_3532
    or dword [ebp-4H], 04H
    neg eax
?_3454: mov dword [ebp-20H], eax
    jmp ?_3532
?_3455: mov eax, dword [ebp-20H]
    movsx ecx, bl
    lea eax, [eax+eax*4]
    lea eax, [ecx+eax*2-30H]
    jmp ?_3454
?_3456: mov dword [ebp-10H], edx
    jmp ?_3532
?_3457: cmp bl, 42
    jnz ?_3458
    lea eax, [ebp+10H]
    push eax
    call ?_3545
    test eax, eax
    pop ecx
    mov dword [ebp-10H], eax
    jge ?_3532
    or dword [ebp-10H], 0FFFFFFFFH
    jmp ?_3532
?_3458: lea eax, [ecx+ecx*4]
    movsx ecx, bl
    lea eax, [ecx+eax*2-30H]
    mov dword [ebp-10H], eax
    jmp ?_3532
?_3459: cmp bl, 73
    jz ?_3462
    cmp bl, 104
    jz ?_3461
    cmp bl, 108
    jz ?_3460
    cmp bl, 119
    jne ?_3532
    or byte [ebp-3H], 08H
    jmp ?_3532
?_3460: or dword [ebp-4H], 10H
    jmp ?_3532
?_3461: or dword [ebp-4H], 20H
    jmp ?_3532
?_3462: cmp byte [edi], 54
    jnz ?_3463
    cmp byte [edi+1H], 52
    jnz ?_3463
    inc edi
    inc edi
    or byte [ebp-3H], 0FFFFFF80H
    mov dword [ebp+0CH], edi
    jmp ?_3532
?_3463: mov dword [ebp-30H], edx
?_3464: mov ecx, dword [?_5475]
    mov dword [ebp-24H], edx
    movzx eax, bl
    test byte [ecx+eax*2+1H], 0FFFFFF80H
    jz ?_3465
    lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    movsx eax, bl
    push eax
    call ?_3535
    mov bl, byte [edi]
    add esp, 12
    inc edi
    mov dword [ebp+0CH], edi
?_3465: lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    movsx eax, bl
    push eax
    call ?_3535
    add esp, 12
    jmp ?_3532
?_3466: movsx eax, bl
    cmp eax, 103
    jg ?_3487
    cmp eax, 101
    jge ?_3472
    cmp eax, 88
    jg ?_3475
    je ?_3494
    sub eax, 67
    je ?_3473
    dec eax
    dec eax
    jz ?_3471
    dec eax
    dec eax
    jz ?_3471
    sub eax, 12
    jne ?_3522
    test word [ebp-4H], 830H
    jnz ?_3467
    or byte [ebp-3H], 08H
?_3467: mov esi, dword [ebp-10H]
    cmp esi, -1
    jnz ?_3468
    mov esi, 2147483647
?_3468: lea eax, [ebp+10H]
    push eax
    call ?_3545
    test word [ebp-4H], 810H
    pop ecx
    mov ecx, eax
    mov dword [ebp-8H], ecx
    je ?_3489
    test ecx, ecx
    jnz ?_3469
    mov ecx, dword [?_5454]
    mov dword [ebp-8H], ecx
?_3469: mov dword [ebp-24H], 1
    mov eax, ecx
?_3470: mov edx, esi
    dec esi
    test edx, edx
    je ?_3488
    cmp word [eax], 0
    je ?_3488
    inc eax
    inc eax
    jmp ?_3470
?_3471: mov dword [ebp-34H], 1
    add bl, 32
?_3472: or dword [ebp-4H], 40H
    lea edi, [ebp-248H]
    cmp ecx, edx
    mov dword [ebp-8H], edi
    jge ?_3481
    mov dword [ebp-10H], 6
    jmp ?_3482
?_3473:
    test word [ebp-4H], 830H
    jnz ?_3474
    or byte [ebp-3H], 08H
?_3474:
    test word [ebp-4H], 810H
    lea eax, [ebp+10H]
    push eax
    jz ?_3476
    call ?_3547
    push eax
    lea eax, [ebp-248H]
    push eax
    call ?_4266
    add esp, 12
    mov dword [ebp-0CH], eax
    test eax, eax
    jge ?_3477
    mov dword [ebp-28H], 1
    jmp ?_3477
?_3475: sub eax, 90
    jz ?_3478
    sub eax, 9
    jz ?_3474
    dec eax
    je ?_3500
    jmp ?_3522
?_3476: call ?_3545
    pop ecx
    mov byte [ebp-248H], al
    mov dword [ebp-0CH], 1
?_3477: lea eax, [ebp-248H]
    mov dword [ebp-8H], eax
    jmp ?_3522
?_3478: lea eax, [ebp+10H]
    push eax
    call ?_3545
    test eax, eax
    pop ecx
    jz ?_3480
    mov ecx, dword [eax+4H]
    test ecx, ecx
    jz ?_3480
    test byte [ebp-3H], 08H
    jz ?_3479
    movsx eax, word [eax]
    shr eax, 1
    mov dword [ebp-8H], ecx
    mov dword [ebp-0CH], eax
    mov dword [ebp-24H], 1
    jmp ?_3522
?_3479: and dword [ebp-24H], 00H
    mov dword [ebp-8H], ecx
    movsx eax, word [eax]
    jmp ?_3521
?_3480: mov eax, dword [?_5453]
    mov dword [ebp-8H], eax
    push eax
    jmp ?_3486
?_3481: jnz ?_3482
    cmp bl, 103
    jnz ?_3482
    mov dword [ebp-10H], 1
?_3482: mov eax, dword [ebp+10H]
    push dword [ebp-34H]
    add eax, 8
    mov dword [ebp+10H], eax
    push dword [ebp-10H]
    mov ecx, dword [eax-8H]
    mov dword [ebp-48H], ecx
    mov eax, dword [eax-4H]
    mov dword [ebp-44H], eax
    movsx eax, bl
    push eax
    lea eax, [ebp-248H]
    push eax
    lea eax, [ebp-48H]
    push eax
    call near [?_5469]
    mov esi, dword [ebp-4H]
    add esp, 20
    and esi, 80H
    jz ?_3483
    cmp dword [ebp-10H], 0
    jnz ?_3483
    lea eax, [ebp-248H]
    push eax
    call near [?_5472]
    pop ecx
?_3483: cmp bl, 103
    jnz ?_3484
    test esi, esi
    jnz ?_3484
    lea eax, [ebp-248H]
    push eax
    call near [?_5470]
    pop ecx
?_3484: cmp byte [ebp-248H], 45
    jnz ?_3485
    or byte [ebp-3H], 01H
    lea edi, [ebp-247H]
    mov dword [ebp-8H], edi
?_3485: push edi
?_3486: call ?_3393
    pop ecx
    jmp ?_3521
?_3487: sub eax, 105
    je ?_3500
    sub eax, 5
    je ?_3497
    dec eax
    je ?_3496
    dec eax
    jz ?_3493
    sub eax, 3
    je ?_3467
    dec eax
    dec eax
    je ?_3501
    sub eax, 3
    jne ?_3522
    mov dword [ebp-2CH], 39
    jmp ?_3495
?_3488: sub eax, ecx
    sar eax, 1
    jmp ?_3521
?_3489: test ecx, ecx
    jnz ?_3490
    mov ecx, dword [?_5453]
    mov dword [ebp-8H], ecx
?_3490: mov eax, ecx
?_3491: mov edx, esi
    dec esi
    test edx, edx
    jz ?_3492
    cmp byte [eax], 0
    jz ?_3492
    inc eax
    jmp ?_3491
?_3492: sub eax, ecx
    jmp ?_3521
?_3493: mov dword [ebp-10H], 8
?_3494: mov dword [ebp-2CH], 7
?_3495: test byte [ebp-4H], 0FFFFFF80H
    mov dword [ebp-0CH], 16
    jz ?_3502
    mov al, byte [ebp-2CH]
    mov byte [ebp-16H], 48
    add al, 81
    mov dword [ebp-1CH], 2
    mov byte [ebp-15H], al
    jmp ?_3502
?_3496: test byte [ebp-4H], 0FFFFFF80H
    mov dword [ebp-0CH], 8
    jz ?_3502
    or byte [ebp-3H], 02H
    jmp ?_3502
?_3497: lea eax, [ebp+10H]
    push eax
    call ?_3545
    test byte [ebp-4H], 20H
    pop ecx
    jz ?_3498
    mov cx, word [ebp-14H]
    mov word [eax], cx
    jmp ?_3499
?_3498: mov ecx, dword [ebp-14H]
    mov dword [eax], ecx
?_3499: mov dword [ebp-28H], 1
    jmp ?_3532
?_3500: or dword [ebp-4H], 40H
?_3501: mov dword [ebp-0CH], 10
?_3502: test byte [ebp-3H], 0FFFFFF80H
    jz ?_3503
    lea eax, [ebp+10H]
    push eax
    call ?_3546
    pop ecx
    jmp ?_3508
?_3503: test byte [ebp-4H], 20H
    jz ?_3506
    test byte [ebp-4H], 40H
    lea eax, [ebp+10H]
    push eax
    jz ?_3505
    call ?_3545
    pop ecx
    movsx eax, ax
?_3504: cdq
    jmp ?_3508
?_3505: call ?_3545
    pop ecx
    movzx eax, ax
    jmp ?_3504
?_3506: test byte [ebp-4H], 40H
    lea eax, [ebp+10H]
    push eax
    jz ?_3507
    call ?_3545
    pop ecx
    jmp ?_3504
?_3507: call ?_3545
    pop ecx
    xor edx, edx
?_3508: test byte [ebp-4H], 40H
    jz ?_3510
    test edx, edx
    jg ?_3510
    jl ?_3509
    test eax, eax
    jnc ?_3510
?_3509: neg eax
    adc edx, 0
    mov esi, eax
    neg edx
    or byte [ebp-3H], 01H
    mov edi, edx
    jmp ?_3511
?_3510: mov esi, eax
    mov edi, edx
?_3511: test byte [ebp-3H], 0FFFFFF80H
    jnz ?_3512
    and edi, 00H
?_3512: cmp dword [ebp-10H], 0
    jge ?_3513
    mov dword [ebp-10H], 1
    jmp ?_3514
?_3513: and dword [ebp-4H], 0FFFFFFF7H
?_3514: mov eax, esi
    or eax, edi
    jnz ?_3515
    and dword [ebp-1CH], 00H
?_3515: lea eax, [ebp-49H]
    mov dword [ebp-8H], eax
?_3516: mov eax, dword [ebp-10H]
    dec dword [ebp-10H]
    test eax, eax
    jg ?_3517
    mov eax, esi
    or eax, edi
    jz ?_3519
?_3517: mov eax, dword [ebp-0CH]
    cdq
    push edx
    push eax
    push edi
    push esi
    mov dword [ebp-40H], eax
    mov dword [ebp-3CH], edx
    call ?_4281
    push dword [ebp-3CH]
    mov ebx, eax
    add ebx, 48
    push dword [ebp-40H]
    push edi
    push esi
    call ?_4275
    cmp ebx, 57
    mov esi, eax
    mov edi, edx
    jle ?_3518
    add ebx, dword [ebp-2CH]
?_3518: mov eax, dword [ebp-8H]
    dec dword [ebp-8H]
    mov byte [eax], bl
    jmp ?_3516
?_3519: lea eax, [ebp-49H]
    sub eax, dword [ebp-8H]
    inc dword [ebp-8H]
    test byte [ebp-3H], 02H
    mov dword [ebp-0CH], eax
    jz ?_3522
    mov ecx, dword [ebp-8H]
    cmp byte [ecx], 48
    jnz ?_3520
    test eax, eax
    jnz ?_3522
?_3520: dec dword [ebp-8H]
    inc eax
    mov ecx, dword [ebp-8H]
    mov byte [ecx], 48
?_3521: mov dword [ebp-0CH], eax
?_3522: cmp dword [ebp-28H], 0
    jne ?_3532
    mov ebx, dword [ebp-4H]
    test bl, 40H
    jz ?_3526
    test bh, 01H
    jz ?_3523
    mov byte [ebp-16H], 45
    jmp ?_3525
?_3523: test bl, 01H
    jz ?_3524
    mov byte [ebp-16H], 43
    jmp ?_3525
?_3524: test bl, 02H
    jz ?_3526
    mov byte [ebp-16H], 32
?_3525: mov dword [ebp-1CH], 1
?_3526: mov esi, dword [ebp-20H]
    sub esi, dword [ebp-1CH]
    sub esi, dword [ebp-0CH]
    test bl, 0CH
    jnz ?_3527
    lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    push esi
    push 32
    call ?_3539
    add esp, 16
?_3527: lea eax, [ebp-14H]
    push eax
    lea eax, [ebp-16H]
    push dword [ebp+8H]
    push dword [ebp-1CH]
    push eax
    call ?_3542
    add esp, 16
    test bl, 08H
    jz ?_3528
    test bl, 04H
    jnz ?_3528
    lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    push esi
    push 48
    call ?_3539
    add esp, 16
?_3528: cmp dword [ebp-24H], 0
    jz ?_3530
    cmp dword [ebp-0CH], 0
    jle ?_3530
    mov eax, dword [ebp-0CH]
    mov ebx, dword [ebp-8H]
    lea edi, [eax-1H]
?_3529: mov ax, word [ebx]
    inc ebx
    push eax
    lea eax, [ebp-38H]
    push eax
    inc ebx
    call ?_4266
    pop ecx
    test eax, eax
    pop ecx
    jle ?_3531
    lea ecx, [ebp-14H]
    push ecx
    push dword [ebp+8H]
    push eax
    lea eax, [ebp-38H]
    push eax
    call ?_3542
    add esp, 16
    mov eax, edi
    dec edi
    test eax, eax
    jnz ?_3529
    jmp ?_3531
?_3530: lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    push dword [ebp-0CH]
    push dword [ebp-8H]
    call ?_3542
    add esp, 16
?_3531: test byte [ebp-4H], 04H
    jz ?_3532
    lea eax, [ebp-14H]
    push eax
    push dword [ebp+8H]
    push esi
    push 32
    call ?_3539
    add esp, 16
?_3532: mov edi, dword [ebp+0CH]
    mov bl, byte [edi]
    inc edi
    test bl, bl
    mov dword [ebp+0CH], edi
    jne ?_3443
?_3533: mov eax, dword [ebp-14H]
    pop edi
    pop esi
    pop ebx
    leave
    ret
?_3534:
    dd ?_3464
    dd ?_3447
    dd ?_3448
    dd ?_3453
    dd ?_3456
    dd ?_3457
    dd ?_3459
    dd ?_3466
?_3535: push ebp
    mov ebp, esp
    mov ecx, dword [ebp+0CH]
    dec dword [ecx+4H]
    js ?_3536
    mov edx, dword [ecx]
    mov al, byte [ebp+8H]
    mov byte [edx], al
    inc dword [ecx]
    movzx eax, al
    jmp ?_3537
?_3536: push ecx
    push dword [ebp+8H]
    call ?_3427
    pop ecx
    pop ecx
?_3537: cmp eax, -1
    mov eax, dword [ebp+10H]
    jnz ?_3538
    or dword [eax], 0FFFFFFFFH
    pop ebp
    ret
?_3538: inc dword [eax]
    pop ebp
    ret
?_3539: push esi
    push edi
    mov edi, dword [esp+10H]
    mov eax, edi
    dec edi
    test eax, eax
    jle ?_3541
    mov esi, dword [esp+18H]
?_3540: push esi
    push dword [esp+18H]
    push dword [esp+14H]
    call ?_3535
    add esp, 12
    cmp dword [esi], -1
    jz ?_3541
    mov eax, edi
    dec edi
    test eax, eax
    jg ?_3540
?_3541: pop edi
    pop esi
    ret
?_3542: push ebx
    mov ebx, dword [esp+0CH]
    mov eax, ebx
    dec ebx
    push esi
    push edi
    test eax, eax
    jle ?_3544
    mov edi, dword [esp+1CH]
    mov esi, dword [esp+10H]
?_3543: movsx eax, byte [esi]
    push edi
    inc esi
    push dword [esp+1CH]
    push eax
    call ?_3535
    add esp, 12
    cmp dword [edi], -1
    jz ?_3544
    mov eax, ebx
    dec ebx
    test eax, eax
    jg ?_3543
?_3544: pop edi
    pop esi
    pop ebx
    ret
?_3545: mov eax, dword [esp+4H]
    add dword [eax], 4
    mov eax, dword [eax]
    mov eax, dword [eax-4H]
    ret
?_3546: mov eax, dword [esp+4H]
    add dword [eax], 8
    mov ecx, dword [eax]
    mov eax, dword [ecx-8H]
    mov edx, dword [ecx-4H]
    ret
?_3547: mov eax, dword [esp+4H]
    add dword [eax], 4
    mov eax, dword [eax]
    mov ax, word [eax-4H]
    ret
?_3548: push ebp
    mov ebp, esp
    sub esp, 72
    push ebx
    push esi
    push edi
    push 1152
    call ?_3109
    mov esi, eax
    pop ecx
    test esi, esi
    jnz ?_3549
    push 27
    call ?_3352
    pop ecx
?_3549: mov dword [?_5809], esi
    mov dword [?_5811], 32
    lea eax, [esi+480H]
?_3550: cmp esi, eax
    jnc ?_3551
    and byte [esi+4H], 00H
    or dword [esi], 0FFFFFFFFH
    and dword [esi+8H], 00H
    mov byte [esi+5H], 10
    mov eax, dword [?_5809]
    add esi, 36
    add eax, 1152
    jmp ?_3550
?_3551: lea eax, [ebp-48H]
    push eax
    call near [imp_GetStartupInfoA]
    cmp word [ebp-16H], 0
    je ?_3561
    mov eax, dword [ebp-14H]
    test eax, eax
    je ?_3561
    mov edi, dword [eax]
    lea ebx, [eax+4H]
    lea eax, [ebx+edi]
    mov dword [ebp-4H], eax
    mov eax, 2048
    cmp edi, eax
    jl ?_3552
    mov edi, eax
?_3552: cmp dword [?_5811], edi
    jge ?_3557
    mov esi, ?_5810
?_3553: push 1152
    call ?_3109
    test eax, eax
    pop ecx
    jz ?_3556
    add dword [?_5811], 32
    mov dword [esi], eax
    lea ecx, [eax+480H]
?_3554: cmp eax, ecx
    jnc ?_3555
    and byte [eax+4H], 00H
    or dword [eax], 0FFFFFFFFH
    and dword [eax+8H], 00H
    mov byte [eax+5H], 10
    mov ecx, dword [esi]
    add eax, 36
    add ecx, 1152
    jmp ?_3554
?_3555: add esi, 4
    cmp dword [?_5811], edi
    jl ?_3553
    jmp ?_3557
?_3556: mov edi, dword [?_5811]
?_3557: xor esi, esi
    test edi, edi
    jle ?_3561
?_3558: mov eax, dword [ebp-4H]
    mov ecx, dword [eax]
    cmp ecx, -1
    jz ?_3560
    mov al, byte [ebx]
    test al, 01H
    jz ?_3560
    test al, 08H
    jnz ?_3559
    push ecx
    call near [imp_GetFileType]
    test eax, eax
    jz ?_3560
?_3559: mov ecx, esi
    mov eax, esi
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    lea eax, [ecx+eax*4]
    mov ecx, dword [ebp-4H]
    mov ecx, dword [ecx]
    mov dword [eax], ecx
    mov cl, byte [ebx]
    mov byte [eax+4H], cl
?_3560: add dword [ebp-4H], 4
    inc esi
    inc ebx
    cmp esi, edi
    jl ?_3558
?_3561: xor ebx, ebx
?_3562: mov ecx, dword [?_5809]
    lea eax, [ebx+ebx*8]
    cmp dword [ecx+eax*4], -1
    lea esi, [ecx+eax*4]
    jnz ?_3567
    test ebx, ebx
    mov byte [esi+4H], -127
    jnz ?_3563
    push -10
    pop eax
    jmp ?_3564
?_3563: mov eax, ebx
    dec eax
    neg eax
    sbb eax, eax
    add eax, -11
?_3564: push eax
    call near [imp_GetStdHandle]
    mov edi, eax
    cmp edi, -1
    jz ?_3565
    push edi
    call near [imp_GetFileType]
    test eax, eax
    jz ?_3565
    and eax, 0FFH
    mov dword [esi], edi
    cmp eax, 2
    jnz ?_3566
?_3565: or byte [esi+4H], 40H
    jmp ?_3568
?_3566: cmp eax, 3
    jnz ?_3568
    or byte [esi+4H], 08H
    jmp ?_3568
?_3567: or byte [esi+4H], 0FFFFFF80H
?_3568: inc ebx
    cmp ebx, 3
    jl ?_3562
    push dword [?_5811]
    call near [imp_SetHandleCount]
    pop edi
    pop esi
    pop ebx
    leave
    ret
?_3569: push ebx
    push esi
    push edi
    mov esi, ?_5809
?_3570: mov eax, dword [esi]
    test eax, eax
    jz ?_3574
    mov edi, eax
    add eax, 1152
    cmp edi, eax
    jnc ?_3573
    lea ebx, [edi+0CH]
?_3571: cmp dword [ebx-4H], 0
    jz ?_3572
    push ebx
    call near [imp_DeleteCriticalSection]
?_3572: mov eax, dword [esi]
    add edi, 36
    add eax, 1152
    add ebx, 36
    cmp edi, eax
    jc ?_3571
?_3573: push dword [esi]
    call ?_3158
    and dword [esi], 00H
    pop ecx
?_3574: add esi, 4
    cmp esi, ?_5811
    jl ?_3570
    pop edi
    pop esi
    pop ebx
    ret
?_3575: push esi
    mov esi, dword [esp+8H]
    cmp esi, dword [?_5811]
    jnc ?_3576
    mov ecx, esi
    mov eax, esi
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    test byte [ecx+eax*4+4H], 01H
    jz ?_3576
    push edi
    push esi
    call ?_4220
    push dword [esp+18H]
    push dword [esp+18H]
    push esi
    call ?_3577
    push esi
    mov edi, eax
    call ?_4223
    add esp, 20
    mov eax, edi
    pop edi
    pop esi
    ret
?_3576: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_3577: push esi
    mov esi, dword [esp+8H]
    push edi
    push esi
    call ?_4218
    cmp eax, -1
    pop ecx
    jnz ?_3578
    call ?_3107
    mov dword [eax], 9
    jmp ?_3581
?_3578: push dword [esp+14H]
    push 0
    push dword [esp+18H]
    push eax
    call near [imp_SetFilePointer]
    mov edi, eax
    cmp edi, -1
    jnz ?_3579
    call near [imp_GetLastError]
    jmp ?_3580
?_3579: xor eax, eax
?_3580: test eax, eax
    jz ?_3582
    push eax
    call ?_3102
    pop ecx
?_3581: or eax, 0FFFFFFFFH
    jmp ?_3583
?_3582: mov ecx, esi
    and esi, 1FH
    sar ecx, 5
    mov eax, esi
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    and byte [ecx+eax*4+4H], 0FFFFFFFDH
    lea eax, [ecx+eax*4+4H]
    mov eax, edi
?_3583: pop edi
    pop esi
    ret
?_3584: push ebx
    push ebp
    push esi
    push edi
    call ?_3621
    mov esi, eax
    cmp dword [esi+38H], 0
    jnz ?_3585
    push 26
    call ?_3109
    mov dword [esi+38H], eax
    pop ecx
    test eax, eax
    mov eax, ?_5579
    jz ?_3586
?_3585: mov eax, dword [esi+38H]
?_3586: mov esi, dword [esp+14H]
    mov ebx, eax
    mov ecx, dword [esi+18H]
    lea edi, [ecx+ecx*2]
    mov ecx, dword [esi+10H]
    lea ebp, [ecx+ecx*2]
    xor ecx, ecx
?_3587: mov dl, byte [?_4992+edi+ecx]
    inc ecx
    mov byte [eax], dl
    mov dl, byte [?_4993+ecx+ebp]
    mov byte [eax+4H], dl
    inc eax
    cmp ecx, 3
    jl ?_3587
    mov byte [eax], 32
    add eax, 4
    mov byte [eax], 32
    push dword [esi+0CH]
    inc eax
    push eax
    call ?_3588
    mov byte [eax], 32
    push dword [esi+8H]
    inc eax
    push eax
    call ?_3588
    mov byte [eax], 58
    push dword [esi+4H]
    inc eax
    push eax
    call ?_3588
    mov byte [eax], 58
    push dword [esi]
    inc eax
    push eax
    call ?_3588
    mov ecx, eax
    push 100
    pop edi
    mov byte [ecx], 32
    mov eax, dword [esi+14H]
    cdq
    idiv edi
    add eax, 19
    inc ecx
    push eax
    push ecx
    call ?_3588
    mov ecx, eax
    mov eax, dword [esi+14H]
    push edi
    cdq
    pop esi
    idiv esi
    push edx
    push ecx
    call ?_3588
    add esp, 48
    mov byte [eax], 10
    and byte [eax+1H], 00H
    mov eax, ebx
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_3588: mov eax, dword [esp+8H]
    push esi
    push 10
    cdq
    pop ecx
    idiv ecx
    mov ecx, dword [esp+8H]
    push 10
    pop esi
    add al, 48
    mov byte [ecx], al
    mov eax, dword [esp+0CH]
    cdq
    idiv esi
    inc ecx
    pop esi
    lea eax, [ecx+1H]
    add dl, 48
    mov byte [ecx], dl
    ret
?_3589: push ebp
    mov ebp, esp
    push esi
    mov esi, dword [ebp+8H]
    cmp dword [esi], 0
    jge ?_3590
    xor eax, eax
    jmp ?_3598
?_3590: call ?_4287
    mov eax, dword [esi]
    cmp eax, 259200
    jle ?_3591
    cmp eax, 2147224447
    jge ?_3591
    sub eax, dword [?_5481]
    mov dword [ebp+8H], eax
    lea eax, [ebp+8H]
    push eax
    call ?_4343
    cmp dword [?_5482], 0
    pop ecx
    mov esi, eax
    je ?_3597
    push esi
    call ?_4310
    test eax, eax
    pop ecx
    je ?_3597
    mov eax, dword [?_5483]
    sub dword [ebp+8H], eax
    lea eax, [ebp+8H]
    push eax
    call ?_4343
    mov esi, eax
    pop ecx
    mov dword [esi+20H], 1
    jmp ?_3597
?_3591: push esi
    call ?_4343
    mov esi, eax
    push esi
    call ?_4310
    pop ecx
    test eax, eax
    mov eax, dword [esi]
    pop ecx
    jz ?_3592
    sub eax, dword [?_5483]
?_3592: sub eax, dword [?_5481]
    push edi
    push 60
    mov dword [ebp+8H], eax
    pop ecx
    cdq
    mov edi, ecx
    idiv edi
    test edx, edx
    mov dword [esi], edx
    jge ?_3593
    add edx, ecx
    mov dword [esi], edx
    sub dword [ebp+8H], ecx
?_3593: mov eax, dword [ebp+8H]
    mov edi, ecx
    cdq
    idiv edi
    add eax, dword [esi+4H]
    mov dword [ebp+8H], eax
    cdq
    idiv edi
    pop edi
    test edx, edx
    mov dword [esi+4H], edx
    jge ?_3594
    add edx, 60
    mov dword [esi+4H], edx
    sub dword [ebp+8H], ecx
?_3594: mov eax, dword [ebp+8H]
    push 24
    cdq
    idiv ecx
    pop ecx
    add eax, dword [esi+8H]
    mov dword [ebp+8H], eax
    cdq
    idiv ecx
    test edx, edx
    mov dword [esi+8H], edx
    jge ?_3595
    add edx, ecx
    mov dword [esi+8H], edx
    sub dword [ebp+8H], ecx
?_3595: mov eax, dword [ebp+8H]
    push 24
    cdq
    pop ecx
    idiv ecx
    mov ecx, eax
    test ecx, ecx
    mov dword [ebp+8H], ecx
    jle ?_3599
    mov eax, dword [esi+18H]
    push 7
    add eax, ecx
    pop ecx
    cdq
    idiv ecx
    mov dword [esi+18H], edx
    mov eax, dword [ebp+8H]
    add dword [esi+0CH], eax
?_3596: mov eax, dword [ebp+8H]
    add dword [esi+1CH], eax
?_3597: mov eax, esi
?_3598: pop esi
    pop ebp
    ret
?_3599: jge ?_3597
    mov eax, dword [esi+18H]
    push 7
    lea eax, [eax+ecx+7H]
    pop ecx
    cdq
    idiv ecx
    mov dword [esi+18H], edx
    mov eax, dword [ebp+8H]
    add dword [esi+0CH], eax
    mov eax, dword [esi+0CH]
    test eax, eax
    jg ?_3596
    add eax, 31
    dec dword [esi+14H]
    mov dword [esi+0CH], eax
    mov dword [esi+1CH], 364
    mov dword [esi+10H], 11
    jmp ?_3597
?_3600: push ebp
    mov ebp, esp
    sub esp, 36
    push ebx
    mov ebx, dword [ebp+8H]
    sub ebx, 1900
    cmp ebx, 70
    jl ?_3604
    cmp ebx, 138
    jg ?_3604
    push esi
    push edi
    mov edi, dword [ebp+0CH]
    mov esi, dword [?_5495+edi*4]
    add esi, dword [ebp+10H]
    test bl, 03H
    jnz ?_3601
    cmp edi, 2
    jle ?_3601
    inc esi
?_3601: call ?_4287
    mov eax, ebx
    lea ecx, [ebx-1H]
    imul eax, eax, 365
    sar ecx, 2
    mov edx, esi
    mov dword [ebp-8H], esi
    add edx, ecx
    mov dword [ebp-10H], ebx
    add eax, edx
    mov edx, dword [ebp+1CH]
    lea ecx, [eax+eax*2]
    mov eax, dword [ebp+14H]
    mov dword [ebp-1CH], eax
    lea ecx, [eax+ecx*8]
    imul ecx, ecx, 60
    add ecx, dword [ebp+18H]
    imul ecx, ecx, 60
    add ecx, dword [?_5481]
    dec edi
    cmp dword [ebp+20H], 1
    mov dword [ebp-14H], edi
    pop edi
    pop esi
    lea ecx, [ecx+edx+7C558180H]
    mov dword [ebp+8H], ecx
    jz ?_3602
    cmp dword [ebp+20H], -1
    jnz ?_3603
    cmp dword [?_5482], 0
    jz ?_3603
    lea eax, [ebp-24H]
    push eax
    call ?_4310
    pop ecx
    mov ecx, dword [ebp+8H]
    test eax, eax
    jz ?_3603
?_3602: add ecx, dword [?_5483]
?_3603: mov eax, ecx
    jmp ?_3605
?_3604: or eax, 0FFFFFFFFH
?_3605: pop ebx
    leave
    ret
?_3606: push esi
    mov esi, dword [imp_InitializeCriticalSection]
    push dword [?_5460]
    call esi
    push dword [?_5459]
    call esi
    push dword [?_5458]
    call esi
    push dword [?_5457]
    call esi
    pop esi
    ret
?_3607: push esi
    push edi
    mov edi, dword [imp_DeleteCriticalSection]
    mov esi, ?_5456
?_3608: mov eax, dword [esi]
    test eax, eax
    jz ?_3609
    cmp esi, ?_5460
    jz ?_3609
    cmp esi, ?_5459
    jz ?_3609
    cmp esi, ?_5458
    jz ?_3609
    cmp esi, ?_5457
    jz ?_3609
    push eax
    call edi
    push dword [esi]
    call ?_3158
    pop ecx
?_3609: add esi, 4
    cmp esi, ?_5461
    jl ?_3608
    push dword [?_5458]
    call edi
    push dword [?_5459]
    call edi
    push dword [?_5460]
    call edi
    push dword [?_5457]
    call edi
    pop edi
    pop esi
    ret
?_3610: push ebp
    mov ebp, esp
    mov eax, dword [ebp+8H]
    push esi
    cmp dword [?_5456+eax*4], 0
    lea esi, [?_5456+eax*4]
    jnz ?_3614
    push edi
    push 24
    call ?_3109
    mov edi, eax
    pop ecx
    test edi, edi
    jnz ?_3611
    push 17
    call ?_3352
    pop ecx
?_3611: push 17
    call ?_3610
    cmp dword [esi], 0
    pop ecx
    push edi
    jnz ?_3612
    call near [imp_InitializeCriticalSection]
    mov dword [esi], edi
    jmp ?_3613
?_3612: call ?_3158
    pop ecx
?_3613: push 17
    call ?_3615
    pop ecx
    pop edi
?_3614: push dword [esi]
    call near [imp_EnterCriticalSection]
    pop esi
    pop ebp
    ret
?_3615: push ebp
    mov ebp, esp
    mov eax, dword [ebp+8H]
    push dword [?_5456+eax*4]
    call near [imp_LeaveCriticalSection]
    pop ebp
    ret
?_3616: push esi
    call ?_3606
    call near [imp_TlsAlloc]
    cmp eax, -1
    mov dword [?_5461], eax
    jz ?_3617
    push 116
    push 1
    call ?_4172
    mov esi, eax
    pop ecx
    test esi, esi
    pop ecx
    jz ?_3617
    push esi
    push dword [?_5461]
    call near [imp_TlsSetValue]
    test eax, eax
    jz ?_3617
    push esi
    call ?_3620
    pop ecx
    call near [imp_GetCurrentThreadId]
    or dword [esi+4H], 0FFFFFFFFH
    push 1
    mov dword [esi], eax
    pop eax
    pop esi
    ret
?_3617: xor eax, eax
    pop esi
    ret
?_3618: call ?_3607
    mov eax, dword [?_5461]
    cmp eax, -1
    jz ?_3619
    push eax
    call near [imp_TlsFree]
    or dword [?_5461], 0FFFFFFFFH
?_3619: ret
?_3620: mov eax, dword [esp+4H]
    mov dword [eax+50H], ?_5497
    mov dword [eax+14H], 1
    ret
?_3621: push esi
    push edi
    call near [imp_GetLastError]
    push dword [?_5461]
    mov edi, eax
    call near [imp_TlsGetValue]
    mov esi, eax
    test esi, esi
    jnz ?_3623
    push 116
    push 1
    call ?_4172
    mov esi, eax
    pop ecx
    test esi, esi
    pop ecx
    jz ?_3622
    push esi
    push dword [?_5461]
    call near [imp_TlsSetValue]
    test eax, eax
    jz ?_3622
    push esi
    call ?_3620
    pop ecx
    call near [imp_GetCurrentThreadId]
    or dword [esi+4H], 0FFFFFFFFH
    mov dword [esi], eax
    jmp ?_3623
?_3622: push 16
    call ?_3352
    pop ecx
?_3623: push edi
    call near [imp_SetLastError]
    mov eax, esi
    pop edi
    pop esi
    ret
?_3624: mov eax, dword [?_5461]
    cmp eax, -1
    je ?_3634
    push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jnz ?_3625
    push eax
    call near [imp_TlsGetValue]
    mov esi, eax
    test esi, esi
    jz ?_3633
?_3625: mov eax, dword [esi+24H]
    test eax, eax
    jz ?_3626
    push eax
    call ?_3158
    pop ecx
?_3626: mov eax, dword [esi+28H]
    test eax, eax
    jz ?_3627
    push eax
    call ?_3158
    pop ecx
?_3627: mov eax, dword [esi+30H]
    test eax, eax
    jz ?_3628
    push eax
    call ?_3158
    pop ecx
?_3628: mov eax, dword [esi+38H]
    test eax, eax
    jz ?_3629
    push eax
    call ?_3158
    pop ecx
?_3629: mov eax, dword [esi+40H]
    test eax, eax
    jz ?_3630
    push eax
    call ?_3158
    pop ecx
?_3630: mov eax, dword [esi+44H]
    test eax, eax
    jz ?_3631
    push eax
    call ?_3158
    pop ecx
?_3631: mov eax, dword [esi+50H]
    cmp eax, ?_5497
    jz ?_3632
    push eax
    call ?_3158
    pop ecx
?_3632: push esi
    call ?_3158
    pop ecx
?_3633: push 0
    push dword [?_5461]
    call near [imp_TlsSetValue]
    pop esi
?_3634: ret
?_3635: mov eax, dword [?_5586]
    test eax, eax
    jz ?_3636
    push dword [esp+4H]
    call eax
    test eax, eax
    pop ecx
    jz ?_3636
    push 1
    pop eax
    ret
?_3636: xor eax, eax
    ret
?_3637: push esi
    mov esi, dword [esp+8H]
    push 0
    and dword [esi], 00H
    call near [imp_GetModuleHandleA]
    cmp word [eax], 23117
    jnz ?_3638
    mov ecx, dword [eax+3CH]
    test ecx, ecx
    jz ?_3638
    add eax, ecx
    mov cl, byte [eax+1AH]
    mov byte [esi], cl
    mov al, byte [eax+1BH]
    mov byte [esi+1H], al
?_3638: pop esi
    ret
?_3639: push ebp
    mov ebp, esp
    mov eax, 4652
    call ?_3168
    lea eax, [ebp-98H]
    push ebx
    push eax
    mov dword [ebp-98H], 148
    call near [imp_GetVersionExA]
    test eax, eax
    jz ?_3640
    cmp dword [ebp-88H], 2
    jnz ?_3640
    cmp dword [ebp-94H], 5
    jc ?_3640
    push 1
    pop eax
    jmp ?_3654
?_3640: lea eax, [ebp-122CH]
    push 4240
    push eax
    push ?_4960
    call near [imp_GetEnvironmentVariableA]
    test eax, eax
    je ?_3653
    xor ebx, ebx
    lea ecx, [ebp-122CH]
    cmp byte [ebp-122CH], bl
    jz ?_3643
?_3641: mov al, byte [ecx]
    cmp al, 97
    jl ?_3642
    cmp al, 122
    jg ?_3642
    sub al, 32
    mov byte [ecx], al
?_3642: inc ecx
    cmp byte [ecx], bl
    jnz ?_3641
?_3643: lea eax, [ebp-122CH]
    push 22
    push eax
    push ?_4959
    call ?_4389
    add esp, 12
    test eax, eax
    jnz ?_3644
    lea eax, [ebp-122CH]
    jmp ?_3648
?_3644: lea eax, [ebp-19CH]
    push 260
    push eax
    push ebx
    call near [imp_GetModuleFileNameA]
    cmp byte [ebp-19CH], bl
    lea ecx, [ebp-19CH]
    jz ?_3647
?_3645: mov al, byte [ecx]
    cmp al, 97
    jl ?_3646
    cmp al, 122
    jg ?_3646
    sub al, 32
    mov byte [ecx], al
?_3646: inc ecx
    cmp byte [ecx], bl
    jnz ?_3645
?_3647: lea eax, [ebp-19CH]
    push eax
    lea eax, [ebp-122CH]
    push eax
    call ?_3222
    pop ecx
    pop ecx
?_3648: cmp eax, ebx
    jz ?_3653
    push 44
    push eax
    call ?_3210
    pop ecx
    cmp eax, ebx
    pop ecx
    jz ?_3653
    inc eax
    mov ecx, eax
    cmp byte [eax], bl
    jz ?_3652
?_3649: cmp byte [ecx], 59
    jnz ?_3650
    mov byte [ecx], bl
    jmp ?_3651
?_3650: inc ecx
?_3651: cmp byte [ecx], bl
    jnz ?_3649
?_3652: push 10
    push ebx
    push eax
    call ?_4353
    add esp, 12
    cmp eax, 2
    jz ?_3654
    cmp eax, 3
    jz ?_3654
    cmp eax, 1
    jz ?_3654
?_3653: lea eax, [ebp-4H]
    push eax
    call ?_3637
    cmp byte [ebp-4H], 6
    pop ecx
    sbb eax, eax
    add eax, 3
?_3654: pop ebx
    leave
    ret
?_3655: xor eax, eax
    push 0
    cmp dword [esp+8H], eax
    push 4096
    sete al
    push eax
    call near [imp_HeapCreate]
    test eax, eax
    mov dword [?_5807], eax
    jz ?_3658
    call ?_3639
    cmp eax, 3
    mov dword [?_5808], eax
    jnz ?_3656
    push 1016
    call ?_3667
    pop ecx
    jmp ?_3657
?_3656: cmp eax, 2
    jnz ?_3659
    call ?_3774
?_3657: test eax, eax
    jnz ?_3659
    push dword [?_5807]
    call near [imp_HeapDestroy]
?_3658: xor eax, eax
    ret
?_3659: push 1
    pop eax
    ret
?_3660: mov eax, dword [?_5808]
    push esi
    cmp eax, 3
    push edi
    jnz ?_3663
    push ebx
    xor ebx, ebx
    cmp dword [?_5804], ebx
    push ebp
    mov ebp, dword [imp_HeapFree]
    jle ?_3662
    mov eax, dword [?_5805]
    mov edi, dword [imp_VirtualFree]
    lea esi, [eax+0CH]
?_3661: push 16384
    push 1048576
    push dword [esi]
    call edi
    push 32768
    push 0
    push dword [esi]
    call edi
    push dword [esi+4H]
    push 0
    push dword [?_5807]
    call ebp
    add esi, 20
    inc ebx
    cmp ebx, dword [?_5804]
    jl ?_3661
?_3662: push dword [?_5805]
    push 0
    push dword [?_5807]
    call ebp
    pop ebp
    pop ebx
    jmp ?_3666
?_3663: cmp eax, 2
    jnz ?_3666
    mov edi, ?_5462
    mov esi, edi
?_3664: mov eax, dword [esi+10H]
    test eax, eax
    jz ?_3665
    push 32768
    push 0
    push eax
    call near [imp_VirtualFree]
?_3665: mov esi, dword [esi]
    cmp esi, edi
    jnz ?_3664
?_3666: push dword [?_5807]
    call near [imp_HeapDestroy]
    pop edi
    pop esi
    ret
?_3667: push 320
    push 0
    push dword [?_5807]
    call near [imp_HeapAlloc]
    test eax, eax
    mov dword [?_5805], eax
    jnz ?_3668
    ret
?_3668: mov ecx, dword [esp+4H]
    and dword [?_5803], 00H
    and dword [?_5804], 00H
    push 1
    mov dword [?_5802], eax
    mov dword [?_5806], ecx
    mov dword [?_5800], 16
    pop eax
    ret
?_3669: mov eax, dword [?_5804]
    lea ecx, [eax+eax*4]
    mov eax, dword [?_5805]
    lea ecx, [eax+ecx*4]
?_3670: cmp eax, ecx
    jnc ?_3671
    mov edx, dword [esp+4H]
    sub edx, dword [eax+0CH]
    cmp edx, 1048576
    jc ?_3672
    add eax, 20
    jmp ?_3670
?_3671: xor eax, eax
?_3672: ret
?_3673: push ebp
    mov ebp, esp
    sub esp, 16
    mov ecx, dword [ebp+8H]
    push ebx
    push esi
    mov esi, dword [ebp+0CH]
    mov eax, dword [ecx+10H]
    push edi
    mov edi, esi
    add esi, -4
    sub edi, dword [ecx+0CH]
    shr edi, 15
    mov ecx, edi
    imul ecx, ecx, 516
    lea ecx, [ecx+eax+144H]
    mov dword [ebp-10H], ecx
    mov ecx, dword [esi]
    dec ecx
    test cl, 01H
    mov dword [ebp-4H], ecx
    jne ?_3696
    mov edx, dword [ecx+esi]
    lea ebx, [ecx+esi]
    mov dword [ebp-0CH], edx
    mov edx, dword [esi-4H]
    mov dword [ebp-8H], edx
    mov edx, dword [ebp-0CH]
    test dl, 01H
    mov dword [ebp+0CH], ebx
    jnz ?_3679
    sar edx, 4
    dec edx
    cmp edx, 63
    jbe ?_3674
    push 63
    pop edx
?_3674: mov ecx, dword [ebx+4H]
    cmp ecx, dword [ebx+8H]
    jnz ?_3677
    cmp edx, 32
    jnc ?_3675
    mov ebx, 2147483648
    mov ecx, edx
    shr ebx, cl
    lea ecx, [edx+eax+4H]
    not ebx
    and dword [eax+edi*4+44H], ebx
    dec byte [ecx]
    jnz ?_3676
    mov ecx, dword [ebp+8H]
    and dword [ecx], ebx
    jmp ?_3676
?_3675: lea ecx, [edx-20H]
    mov ebx, 2147483648
    shr ebx, cl
    lea ecx, [edx+eax+4H]
    not ebx
    and dword [eax+edi*4+0C4H], ebx
    dec byte [ecx]
    jnz ?_3676
    mov ecx, dword [ebp+8H]
    and dword [ecx+4H], ebx
?_3676: mov ecx, dword [ebp-4H]
    mov ebx, dword [ebp+0CH]
    jmp ?_3678
?_3677: mov ecx, dword [ebp-4H]
?_3678: mov edx, dword [ebx+8H]
    mov ebx, dword [ebx+4H]
    add ecx, dword [ebp-0CH]
    mov dword [edx+4H], ebx
    mov edx, dword [ebp+0CH]
    mov dword [ebp-4H], ecx
    mov ebx, dword [edx+4H]
    mov edx, dword [edx+8H]
    mov dword [ebx+8H], edx
?_3679: mov edx, ecx
    sar edx, 4
    dec edx
    cmp edx, 63
    jbe ?_3680
    push 63
    pop edx
?_3680: mov ebx, dword [ebp-8H]
    and ebx, 01H
    mov dword [ebp-0CH], ebx
    jne ?_3686
    sub esi, dword [ebp-8H]
    mov ebx, dword [ebp-8H]
    sar ebx, 4
    push 63
    mov dword [ebp+0CH], esi
    dec ebx
    pop esi
    cmp ebx, esi
    jbe ?_3681
    mov ebx, esi
?_3681: add ecx, dword [ebp-8H]
    mov edx, ecx
    mov dword [ebp-4H], ecx
    sar edx, 4
    dec edx
    cmp edx, esi
    jbe ?_3682
    mov edx, esi
?_3682: cmp ebx, edx
    jz ?_3685
    mov ecx, dword [ebp+0CH]
    mov esi, dword [ecx+4H]
    cmp esi, dword [ecx+8H]
    jnz ?_3684
    cmp ebx, 32
    jnc ?_3683
    mov esi, 2147483648
    mov ecx, ebx
    shr esi, cl
    not esi
    and dword [eax+edi*4+44H], esi
    dec byte [ebx+eax+4H]
    jnz ?_3684
    mov ecx, dword [ebp+8H]
    and dword [ecx], esi
    jmp ?_3684
?_3683: lea ecx, [ebx-20H]
    mov esi, 2147483648
    shr esi, cl
    not esi
    and dword [eax+edi*4+0C4H], esi
    dec byte [ebx+eax+4H]
    jnz ?_3684
    mov ecx, dword [ebp+8H]
    and dword [ecx+4H], esi
?_3684: mov ecx, dword [ebp+0CH]
    mov esi, dword [ecx+8H]
    mov ecx, dword [ecx+4H]
    mov dword [esi+4H], ecx
    mov ecx, dword [ebp+0CH]
    mov esi, dword [ecx+4H]
    mov ecx, dword [ecx+8H]
    mov dword [esi+8H], ecx
?_3685: mov esi, dword [ebp+0CH]
    jmp ?_3687
?_3686: mov ebx, dword [ebp+8H]
?_3687: cmp dword [ebp-0CH], 0
    jnz ?_3688
    cmp ebx, edx
    je ?_3692
?_3688: mov ecx, dword [ebp-10H]
    mov ebx, dword [ecx+edx*8+4H]
    lea ecx, [ecx+edx*8]
    mov dword [esi+4H], ebx
    mov dword [esi+8H], ecx
    mov dword [ecx+4H], esi
    mov ecx, dword [esi+4H]
    mov dword [ecx+8H], esi
    mov ecx, dword [esi+4H]
    cmp ecx, dword [esi+8H]
    jnz ?_3692
    mov cl, byte [edx+eax+4H]
    cmp edx, 32
    mov byte [ebp+0FH], cl
    inc cl
    mov byte [edx+eax+4H], cl
    jnc ?_3690
    cmp byte [ebp+0FH], 0
    jnz ?_3689
    mov ebx, 2147483648
    mov ecx, edx
    shr ebx, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx], ebx
?_3689: mov ebx, 2147483648
    mov ecx, edx
    shr ebx, cl
    lea eax, [eax+edi*4+44H]
    or dword [eax], ebx
    jmp ?_3692
?_3690: cmp byte [ebp+0FH], 0
    jnz ?_3691
    lea ecx, [edx-20H]
    mov ebx, 2147483648
    shr ebx, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx+4H], ebx
?_3691: lea ecx, [edx-20H]
    mov edx, 2147483648
    shr edx, cl
    lea eax, [eax+edi*4+0C4H]
    or dword [eax], edx
?_3692: mov eax, dword [ebp-4H]
    mov dword [esi], eax
    mov dword [eax+esi-4H], eax
    mov eax, dword [ebp-10H]
    dec dword [eax]
    jne ?_3696
    mov eax, dword [?_5803]
    test eax, eax
    je ?_3695
    mov ecx, dword [?_5801]
    mov esi, dword [imp_VirtualFree]
    shl ecx, 15
    add ecx, dword [eax+0CH]
    mov ebx, 32768
    push 16384
    push ebx
    push ecx
    call esi
    mov ecx, dword [?_5801]
    mov eax, dword [?_5803]
    mov edx, 2147483648
    shr edx, cl
    or dword [eax+8H], edx
    mov eax, dword [?_5803]
    mov ecx, dword [?_5801]
    mov eax, dword [eax+10H]
    and dword [eax+ecx*4+0C4H], 00H
    mov eax, dword [?_5803]
    mov eax, dword [eax+10H]
    dec byte [eax+43H]
    mov eax, dword [?_5803]
    mov ecx, dword [eax+10H]
    cmp byte [ecx+43H], 0
    jnz ?_3693
    and dword [eax+4H], 0FFFFFFFEH
    mov eax, dword [?_5803]
?_3693: cmp dword [eax+8H], -1
    jnz ?_3695
    push ebx
    push 0
    push dword [eax+0CH]
    call esi
    mov eax, dword [?_5803]
    push dword [eax+10H]
    push 0
    push dword [?_5807]
    call near [imp_HeapFree]
    mov eax, dword [?_5804]
    mov edx, dword [?_5805]
    lea eax, [eax+eax*4]
    shl eax, 2
    mov ecx, eax
    mov eax, dword [?_5803]
    sub ecx, eax
    lea ecx, [ecx+edx-14H]
    push ecx
    lea ecx, [eax+14H]
    push ecx
    push eax
    call ?_3251
    mov eax, dword [ebp+8H]
    add esp, 12
    dec dword [?_5804]
    cmp eax, dword [?_5803]
    jbe ?_3694
    sub dword [ebp+8H], 20
?_3694: mov eax, dword [?_5805]
    mov dword [?_5802], eax
?_3695: mov eax, dword [ebp+8H]
    mov dword [?_5801], edi
    mov dword [?_5803], eax
?_3696: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3697: push ebp
    mov ebp, esp
    sub esp, 20
    mov eax, dword [?_5804]
    mov edx, dword [?_5805]
    push ebx
    push esi
    lea eax, [eax+eax*4]
    push edi
    lea edi, [edx+eax*4]
    mov eax, dword [ebp+8H]
    mov dword [ebp-4H], edi
    lea ecx, [eax+17H]
    and ecx, 0FFFFFFF0H
    mov dword [ebp-10H], ecx
    sar ecx, 4
    dec ecx
    cmp ecx, 32
    jge ?_3698
    or esi, 0FFFFFFFFH
    shr esi, cl
    or dword [ebp-8H], 0FFFFFFFFH
    mov dword [ebp-0CH], esi
    jmp ?_3699
?_3698: add ecx, -32
    or eax, 0FFFFFFFFH
    xor esi, esi
    shr eax, cl
    mov dword [ebp-0CH], esi
    mov dword [ebp-8H], eax
?_3699: mov eax, dword [?_5802]
    mov ebx, eax
    cmp ebx, edi
    mov dword [ebp+8H], ebx
    jnc ?_3701
?_3700: mov ecx, dword [ebx+4H]
    mov edi, dword [ebx]
    and ecx, dword [ebp-8H]
    and edi, esi
    or ecx, edi
    jnz ?_3701
    add ebx, 20
    cmp ebx, dword [ebp-4H]
    mov dword [ebp+8H], ebx
    jc ?_3700
?_3701: cmp ebx, dword [ebp-4H]
    jnz ?_3713
    mov ebx, edx
?_3702: cmp ebx, eax
    mov dword [ebp+8H], ebx
    jnc ?_3704
    mov ecx, dword [ebx+4H]
    mov edi, dword [ebx]
    and ecx, dword [ebp-8H]
    and edi, esi
    or ecx, edi
    jnz ?_3703
    add ebx, 20
    jmp ?_3702
?_3703: cmp ebx, eax
?_3704: jnz ?_3713
?_3705: cmp ebx, dword [ebp-4H]
    jnc ?_3707
    cmp dword [ebx+8H], 0
    jnz ?_3706
    add ebx, 20
    mov dword [ebp+8H], ebx
    jmp ?_3705
?_3706: cmp ebx, dword [ebp-4H]
?_3707: jnz ?_3711
    mov ebx, edx
?_3708: cmp ebx, eax
    mov dword [ebp+8H], ebx
    jnc ?_3710
    cmp dword [ebx+8H], 0
    jnz ?_3709
    add ebx, 20
    jmp ?_3708
?_3709: cmp ebx, eax
?_3710: jnz ?_3711
    call ?_3733
    mov ebx, eax
    test ebx, ebx
    mov dword [ebp+8H], ebx
    jz ?_3712
?_3711: push ebx
    call ?_3738
    pop ecx
    mov ecx, dword [ebx+10H]
    mov dword [ecx], eax
    mov eax, dword [ebx+10H]
    cmp dword [eax], -1
    jnz ?_3713
?_3712: xor eax, eax
    jmp ?_3732
?_3713: mov dword [?_5802], ebx
    mov eax, dword [ebx+10H]
    mov edx, dword [eax]
    cmp edx, -1
    mov dword [ebp-4H], edx
    jz ?_3714
    mov ecx, dword [eax+edx*4+0C4H]
    mov edi, dword [eax+edx*4+44H]
    and ecx, dword [ebp-8H]
    and edi, esi
    or ecx, edi
    jnz ?_3717
?_3714: mov edx, dword [eax+0C4H]
    mov esi, dword [eax+44H]
    and edx, dword [ebp-8H]
    and esi, dword [ebp-0CH]
    and dword [ebp-4H], 00H
    lea ecx, [eax+44H]
    or edx, esi
    mov esi, dword [ebp-0CH]
    jnz ?_3716
?_3715: mov edx, dword [ecx+84H]
    inc dword [ebp-4H]
    and edx, dword [ebp-8H]
    add ecx, 4
    mov edi, esi
    and edi, dword [ecx]
    or edx, edi
    jz ?_3715
?_3716: mov edx, dword [ebp-4H]
?_3717: mov ecx, edx
    xor edi, edi
    imul ecx, ecx, 516
    lea ecx, [ecx+eax+144H]
    mov dword [ebp-0CH], ecx
    mov ecx, dword [eax+edx*4+44H]
    and ecx, esi
    jnz ?_3718
    mov ecx, dword [eax+edx*4+0C4H]
    push 32
    and ecx, dword [ebp-8H]
    pop edi
?_3718: test ecx, ecx
    jl ?_3719
    shl ecx, 1
    inc edi
    jmp ?_3718
?_3719: mov ecx, dword [ebp-0CH]
    mov edx, dword [ecx+edi*8+4H]
    mov ecx, dword [edx]
    sub ecx, dword [ebp-10H]
    mov esi, ecx
    mov dword [ebp-8H], ecx
    sar esi, 4
    dec esi
    cmp esi, 63
    jle ?_3720
    push 63
    pop esi
?_3720: cmp esi, edi
    je ?_3728
    mov ecx, dword [edx+4H]
    cmp ecx, dword [edx+8H]
    jnz ?_3723
    cmp edi, 32
    jge ?_3721
    mov ebx, 2147483648
    mov ecx, edi
    shr ebx, cl
    mov ecx, dword [ebp-4H]
    lea edi, [eax+edi+4H]
    not ebx
    mov dword [ebp-14H], ebx
    and ebx, dword [eax+ecx*4+44H]
    mov dword [eax+ecx*4+44H], ebx
    dec byte [edi]
    jnz ?_3722
    mov ebx, dword [ebp+8H]
    mov ecx, dword [ebp-14H]
    and dword [ebx], ecx
    jmp ?_3723
?_3721: lea ecx, [edi-20H]
    mov ebx, 2147483648
    shr ebx, cl
    mov ecx, dword [ebp-4H]
    lea edi, [eax+edi+4H]
    lea ecx, [eax+ecx*4+0C4H]
    not ebx
    and dword [ecx], ebx
    dec byte [edi]
    mov dword [ebp-14H], ebx
    jnz ?_3722
    mov ebx, dword [ebp+8H]
    mov ecx, dword [ebp-14H]
    and dword [ebx+4H], ecx
    jmp ?_3723
?_3722: mov ebx, dword [ebp+8H]
?_3723: mov ecx, dword [edx+8H]
    mov edi, dword [edx+4H]
    cmp dword [ebp-8H], 0
    mov dword [ecx+4H], edi
    mov ecx, dword [edx+4H]
    mov edi, dword [edx+8H]
    mov dword [ecx+8H], edi
    je ?_3729
    mov ecx, dword [ebp-0CH]
    mov edi, dword [ecx+esi*8+4H]
    lea ecx, [ecx+esi*8]
    mov dword [edx+4H], edi
    mov dword [edx+8H], ecx
    mov dword [ecx+4H], edx
    mov ecx, dword [edx+4H]
    mov dword [ecx+8H], edx
    mov ecx, dword [edx+4H]
    cmp ecx, dword [edx+8H]
    jnz ?_3727
    mov cl, byte [esi+eax+4H]
    cmp esi, 32
    mov byte [ebp+0BH], cl
    jge ?_3725
    inc cl
    cmp byte [ebp+0BH], 0
    mov byte [esi+eax+4H], cl
    jnz ?_3724
    mov edi, 2147483648
    mov ecx, esi
    shr edi, cl
    or dword [ebx], edi
?_3724: mov edi, 2147483648
    mov ecx, esi
    shr edi, cl
    mov ecx, dword [ebp-4H]
    or dword [eax+ecx*4+44H], edi
    jmp ?_3727
?_3725: inc cl
    cmp byte [ebp+0BH], 0
    mov byte [esi+eax+4H], cl
    jnz ?_3726
    lea ecx, [esi-20H]
    mov edi, 2147483648
    shr edi, cl
    or dword [ebx+4H], edi
?_3726: mov ecx, dword [ebp-4H]
    lea edi, [eax+ecx*4+0C4H]
    lea ecx, [esi-20H]
    mov esi, 2147483648
    shr esi, cl
    or dword [edi], esi
?_3727: mov ecx, dword [ebp-8H]
?_3728: test ecx, ecx
    jz ?_3730
    mov dword [edx], ecx
    mov dword [ecx+edx-4H], ecx
    jmp ?_3730
?_3729: mov ecx, dword [ebp-8H]
?_3730: mov esi, dword [ebp-10H]
    add edx, ecx
    lea ecx, [esi+1H]
    mov dword [edx], ecx
    mov dword [edx+esi-4H], ecx
    mov esi, dword [ebp-0CH]
    mov ecx, dword [esi]
    test ecx, ecx
    lea edi, [ecx+1H]
    mov dword [esi], edi
    jnz ?_3731
    cmp ebx, dword [?_5803]
    jnz ?_3731
    mov ecx, dword [ebp-4H]
    cmp ecx, dword [?_5801]
    jnz ?_3731
    and dword [?_5803], 00H
?_3731: mov ecx, dword [ebp-4H]
    mov dword [eax], ecx
    lea eax, [edx+4H]
?_3732: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3733: mov eax, dword [?_5804]
    mov ecx, dword [?_5800]
    push esi
    push edi
    xor edi, edi
    cmp eax, ecx
    jnz ?_3734
    lea eax, [ecx+ecx*4+50H]
    shl eax, 2
    push eax
    push dword [?_5805]
    push edi
    push dword [?_5807]
    call near [imp_HeapReAlloc]
    cmp eax, edi
    jz ?_3735
    add dword [?_5800], 16
    mov dword [?_5805], eax
    mov eax, dword [?_5804]
?_3734: mov ecx, dword [?_5805]
    push 16836
    push 8
    lea eax, [eax+eax*4]
    push dword [?_5807]
    lea esi, [ecx+eax*4]
    call near [imp_HeapAlloc]
    cmp eax, edi
    mov dword [esi+10H], eax
    jz ?_3735
    push 4
    push 8192
    push 1048576
    push edi
    call near [imp_VirtualAlloc]
    cmp eax, edi
    mov dword [esi+0CH], eax
    jnz ?_3736
    push dword [esi+10H]
    push edi
    push dword [?_5807]
    call near [imp_HeapFree]
?_3735: xor eax, eax
    jmp ?_3737
?_3736: or dword [esi+8H], 0FFFFFFFFH
    mov dword [esi], edi
    mov dword [esi+4H], edi
    inc dword [?_5804]
    mov eax, dword [esi+10H]
    or dword [eax], 0FFFFFFFFH
    mov eax, esi
?_3737: pop edi
    pop esi
    ret
?_3738: push ebp
    mov ebp, esp
    push ecx
    mov ecx, dword [ebp+8H]
    push ebx
    push esi
    push edi
    mov esi, dword [ecx+10H]
    mov eax, dword [ecx+8H]
    xor ebx, ebx
?_3739: test eax, eax
    jl ?_3740
    shl eax, 1
    inc ebx
    jmp ?_3739
?_3740: mov eax, ebx
    push 63
    imul eax, eax, 516
    pop edx
    lea eax, [eax+esi+144H]
    mov dword [ebp-4H], eax
?_3741: mov dword [eax+8H], eax
    mov dword [eax+4H], eax
    add eax, 8
    dec edx
    jnz ?_3741
    mov edi, ebx
    push 4
    shl edi, 15
    add edi, dword [ecx+0CH]
    push 4096
    push 32768
    push edi
    call near [imp_VirtualAlloc]
    test eax, eax
    jnz ?_3742
    or eax, 0FFFFFFFFH
    jmp ?_3746
?_3742: lea edx, [edi+7000H]
    cmp edi, edx
    ja ?_3744
    lea eax, [edi+10H]
?_3743: or dword [eax-8H], 0FFFFFFFFH
    or dword [eax+0FECH], 0FFFFFFFFH
    lea ecx, [eax+0FFCH]
    mov dword [eax-4H], 4080
    mov dword [eax], ecx
    lea ecx, [eax-1004H]
    mov dword [eax+4H], ecx
    mov dword [eax+0FE8H], 4080
    add eax, 4096
    lea ecx, [eax-10H]
    cmp ecx, edx
    jbe ?_3743
?_3744: mov eax, dword [ebp-4H]
    lea ecx, [edi+0CH]
    add eax, 504
    push 1
    pop edi
    mov dword [eax+4H], ecx
    mov dword [ecx+8H], eax
    lea ecx, [edx+0CH]
    mov dword [eax+8H], ecx
    mov dword [ecx+4H], eax
    and dword [esi+ebx*4+44H], 00H
    mov dword [esi+ebx*4+0C4H], edi
    mov al, byte [esi+43H]
    mov cl, al
    inc cl
    test al, al
    mov eax, dword [ebp+8H]
    mov byte [esi+43H], cl
    jnz ?_3745
    or dword [eax+4H], edi
?_3745: mov edx, 2147483648
    mov ecx, ebx
    shr edx, cl
    not edx
    and dword [eax+8H], edx
    mov eax, ebx
?_3746: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3747: push ebp
    mov ebp, esp
    sub esp, 12
    mov ecx, dword [ebp+8H]
    mov eax, dword [ebp+10H]
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+0CH]
    mov edx, edi
    lea esi, [eax+17H]
    sub edx, dword [ecx+0CH]
    mov eax, dword [ecx+10H]
    and esi, 0FFFFFFF0H
    shr edx, 15
    mov ecx, edx
    imul ecx, ecx, 516
    lea ecx, [ecx+eax+144H]
    mov dword [ebp-0CH], ecx
    mov ecx, dword [edi-4H]
    dec ecx
    cmp esi, ecx
    mov dword [ebp+10H], ecx
    mov ebx, dword [ecx+edi-4H]
    lea edi, [ecx+edi-4H]
    mov dword [ebp-4H], ebx
    jle ?_3760
    test bl, 01H
    jne ?_3759
    add ebx, ecx
    cmp esi, ebx
    jg ?_3759
    mov ecx, dword [ebp-4H]
    sar ecx, 4
    dec ecx
    cmp ecx, 63
    mov dword [ebp-8H], ecx
    jbe ?_3748
    push 63
    pop ecx
    mov dword [ebp-8H], ecx
?_3748: mov ebx, dword [edi+4H]
    cmp ebx, dword [edi+8H]
    jnz ?_3750
    cmp ecx, 32
    jnc ?_3749
    mov ebx, 2147483648
    shr ebx, cl
    mov ecx, dword [ebp-8H]
    lea ecx, [ecx+eax+4H]
    not ebx
    and dword [eax+edx*4+44H], ebx
    dec byte [ecx]
    jnz ?_3750
    mov ecx, dword [ebp+8H]
    and dword [ecx], ebx
    jmp ?_3750
?_3749: add ecx, -32
    mov ebx, 2147483648
    shr ebx, cl
    mov ecx, dword [ebp-8H]
    lea ecx, [ecx+eax+4H]
    not ebx
    and dword [eax+edx*4+0C4H], ebx
    dec byte [ecx]
    jnz ?_3750
    mov ecx, dword [ebp+8H]
    and dword [ecx+4H], ebx
?_3750: mov ecx, dword [edi+8H]
    mov ebx, dword [edi+4H]
    mov dword [ecx+4H], ebx
    mov ecx, dword [edi+4H]
    mov edi, dword [edi+8H]
    mov dword [ecx+8H], edi
    mov ecx, dword [ebp+10H]
    sub ecx, esi
    add dword [ebp-4H], ecx
    cmp dword [ebp-4H], 0
    jle ?_3757
    mov edi, dword [ebp-4H]
    mov ecx, dword [ebp+0CH]
    sar edi, 4
    dec edi
    lea ecx, [ecx+esi-4H]
    cmp edi, 63
    jbe ?_3751
    push 63
    pop edi
?_3751: mov ebx, dword [ebp-0CH]
    lea ebx, [ebx+edi*8]
    mov dword [ebp+10H], ebx
    mov ebx, dword [ebx+4H]
    mov dword [ecx+4H], ebx
    mov ebx, dword [ebp+10H]
    mov dword [ecx+8H], ebx
    mov dword [ebx+4H], ecx
    mov ebx, dword [ecx+4H]
    mov dword [ebx+8H], ecx
    mov ebx, dword [ecx+4H]
    cmp ebx, dword [ecx+8H]
    jnz ?_3756
    mov cl, byte [edi+eax+4H]
    cmp edi, 32
    mov byte [ebp+13H], cl
    inc cl
    mov byte [edi+eax+4H], cl
    jnc ?_3753
    cmp byte [ebp+13H], 0
    jnz ?_3752
    mov ebx, 2147483648
    mov ecx, edi
    shr ebx, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx], ebx
?_3752: lea eax, [eax+edx*4+44H]
    mov edx, 2147483648
    mov ecx, edi
    jmp ?_3755
?_3753: cmp byte [ebp+13H], 0
    jnz ?_3754
    lea ecx, [edi-20H]
    mov ebx, 2147483648
    shr ebx, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx+4H], ebx
?_3754: lea eax, [eax+edx*4+0C4H]
    lea ecx, [edi-20H]
    mov edx, 2147483648
?_3755: shr edx, cl
    or dword [eax], edx
?_3756: mov edx, dword [ebp+0CH]
    mov ecx, dword [ebp-4H]
    lea eax, [edx+esi-4H]
    mov dword [eax], ecx
    mov dword [ecx+eax-4H], ecx
    jmp ?_3758
?_3757: mov edx, dword [ebp+0CH]
?_3758: lea eax, [esi+1H]
    mov dword [edx-4H], eax
    mov dword [edx+esi-8H], eax
    jmp ?_3772
?_3759: xor eax, eax
    jmp ?_3773
?_3760: jge ?_3772
    mov ebx, dword [ebp+0CH]
    sub dword [ebp+10H], esi
    lea ecx, [esi+1H]
    mov dword [ebx-4H], ecx
    lea ebx, [ebx+esi-4H]
    mov esi, dword [ebp+10H]
    mov dword [ebp+0CH], ebx
    sar esi, 4
    dec esi
    mov dword [ebx-4H], ecx
    cmp esi, 63
    jbe ?_3761
    push 63
    pop esi
?_3761: test byte [ebp-4H], 01H
    jne ?_3766
    mov esi, dword [ebp-4H]
    sar esi, 4
    dec esi
    cmp esi, 63
    jbe ?_3762
    push 63
    pop esi
?_3762: mov ecx, dword [edi+4H]
    cmp ecx, dword [edi+8H]
    jnz ?_3765
    cmp esi, 32
    jnc ?_3763
    mov ebx, 2147483648
    mov ecx, esi
    shr ebx, cl
    lea esi, [esi+eax+4H]
    not ebx
    and dword [eax+edx*4+44H], ebx
    dec byte [esi]
    jnz ?_3764
    mov ecx, dword [ebp+8H]
    and dword [ecx], ebx
    jmp ?_3764
?_3763: lea ecx, [esi-20H]
    mov ebx, 2147483648
    shr ebx, cl
    lea ecx, [esi+eax+4H]
    not ebx
    and dword [eax+edx*4+0C4H], ebx
    dec byte [ecx]
    jnz ?_3764
    mov ecx, dword [ebp+8H]
    and dword [ecx+4H], ebx
?_3764: mov ebx, dword [ebp+0CH]
?_3765: mov ecx, dword [edi+8H]
    mov esi, dword [edi+4H]
    mov dword [ecx+4H], esi
    mov ecx, dword [edi+4H]
    mov esi, dword [edi+8H]
    mov dword [ecx+8H], esi
    mov esi, dword [ebp+10H]
    add esi, dword [ebp-4H]
    mov dword [ebp+10H], esi
    sar esi, 4
    dec esi
    cmp esi, 63
    jbe ?_3766
    push 63
    pop esi
?_3766: mov ecx, dword [ebp-0CH]
    mov edi, dword [ecx+esi*8+4H]
    lea ecx, [ecx+esi*8]
    mov dword [ebx+4H], edi
    mov dword [ebx+8H], ecx
    mov dword [ecx+4H], ebx
    mov ecx, dword [ebx+4H]
    mov dword [ecx+8H], ebx
    mov ecx, dword [ebx+4H]
    cmp ecx, dword [ebx+8H]
    jnz ?_3771
    mov cl, byte [esi+eax+4H]
    cmp esi, 32
    mov byte [ebp+0FH], cl
    inc cl
    mov byte [esi+eax+4H], cl
    jnc ?_3768
    cmp byte [ebp+0FH], 0
    jnz ?_3767
    mov edi, 2147483648
    mov ecx, esi
    shr edi, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx], edi
?_3767: lea eax, [eax+edx*4+44H]
    mov edx, 2147483648
    mov ecx, esi
    jmp ?_3770
?_3768: cmp byte [ebp+0FH], 0
    jnz ?_3769
    lea ecx, [esi-20H]
    mov edi, 2147483648
    shr edi, cl
    mov ecx, dword [ebp+8H]
    or dword [ecx+4H], edi
?_3769: lea eax, [eax+edx*4+0C4H]
    lea ecx, [esi-20H]
    mov edx, 2147483648
?_3770: shr edx, cl
    or dword [eax], edx
?_3771: mov eax, dword [ebp+10H]
    mov dword [ebx], eax
    mov dword [eax+ebx-4H], eax
?_3772: push 1
    pop eax
?_3773: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3774: cmp dword [?_5464], -1
    push ebx
    push ebp
    push esi
    push edi
    jnz ?_3775
    mov esi, ?_5462
    jmp ?_3776
?_3775: push 8224
    push 0
    push dword [?_5807]
    call near [imp_HeapAlloc]
    mov esi, eax
    test esi, esi
    je ?_3785
?_3776: mov ebp, dword [imp_VirtualAlloc]
    push 4
    push 8192
    push 4194304
    push 0
    call ebp
    mov edi, eax
    test edi, edi
    je ?_3784
    push 4
    mov ebx, 65536
    push 4096
    push ebx
    push edi
    call ebp
    test eax, eax
    je ?_3783
    mov eax, ?_5462
    cmp esi, eax
    jnz ?_3778
    cmp dword [?_5462], 0
    jnz ?_3777
    mov dword [?_5462], eax
?_3777: cmp dword [?_5463], 0
    jnz ?_3779
    mov dword [?_5463], eax
    jmp ?_3779
?_3778: mov dword [esi], eax
    mov eax, dword [?_5463]
    mov dword [esi+4H], eax
    mov dword [?_5463], esi
    mov eax, dword [esi+4H]
    mov dword [eax], esi
?_3779: lea eax, [edi+400000H]
    lea ecx, [esi+98H]
    mov dword [esi+14H], eax
    lea eax, [esi+18H]
    mov dword [esi+0CH], ecx
    mov dword [esi+10H], edi
    mov dword [esi+8H], eax
    xor ebp, ebp
    mov ecx, 241
?_3780: xor edx, edx
    cmp ebp, 16
    setge dl
    dec edx
    and edx, ecx
    dec edx
    inc ebp
    mov dword [eax], edx
    mov dword [eax+4H], ecx
    add eax, 8
    cmp ebp, 1024
    jl ?_3780
    push ebx
    push 0
    push edi
    call ?_4392
    add esp, 12
?_3781: mov eax, dword [esi+10H]
    add eax, ebx
    cmp edi, eax
    jnc ?_3782
    or byte [edi+0F8H], 0FFFFFFFFH
    lea eax, [edi+8H]
    mov dword [edi], eax
    mov dword [edi+4H], 240
    add edi, 4096
    jmp ?_3781
?_3782: mov eax, esi
    jmp ?_3786
?_3783: push 32768
    push 0
    push edi
    call near [imp_VirtualFree]
?_3784: cmp esi, ?_5462
    jz ?_3785
    push esi
    push 0
    push dword [?_5807]
    call near [imp_HeapFree]
?_3785: xor eax, eax
?_3786: pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_3787: push esi
    mov esi, dword [esp+8H]
    push 32768
    push 0
    push dword [esi+10H]
    call near [imp_VirtualFree]
    cmp dword [?_5466], esi
    jnz ?_3788
    mov eax, dword [esi+4H]
    mov dword [?_5466], eax
?_3788: cmp esi, ?_5462
    jz ?_3789
    mov eax, dword [esi+4H]
    mov ecx, dword [esi]
    push esi
    push 0
    mov dword [eax], ecx
    mov eax, dword [esi]
    mov ecx, dword [esi+4H]
    mov dword [eax+4H], ecx
    push dword [?_5807]
    call near [imp_HeapFree]
    pop esi
    ret
?_3789: or dword [?_5464], 0FFFFFFFFH
    pop esi
    ret
?_3790: push ebp
    mov ebp, esp
    push ecx
    push ebx
    push esi
    mov esi, dword [?_5463]
    push edi
?_3791: cmp dword [esi+10H], -1
    je ?_3799
    and dword [ebp-4H], 00H
    lea edi, [esi+2010H]
    mov ebx, 4190208
?_3792: cmp dword [edi], 240
    jnz ?_3795
    mov eax, ebx
    push 16384
    add eax, dword [esi+10H]
    push 4096
    push eax
    call near [imp_VirtualFree]
    test eax, eax
    jz ?_3795
    or dword [edi], 0FFFFFFFFH
    dec dword [?_5587]
    mov eax, dword [esi+0CH]
    test eax, eax
    jz ?_3793
    cmp eax, edi
    jbe ?_3794
?_3793: mov dword [esi+0CH], edi
?_3794: inc dword [ebp-4H]
    dec dword [ebp+8H]
    jz ?_3796
?_3795: sub ebx, 4096
    sub edi, 8
    test ebx, ebx
    jge ?_3792
?_3796: cmp dword [ebp-4H], 0
    mov ecx, esi
    mov esi, dword [esi+4H]
    jz ?_3799
    cmp dword [ecx+18H], -1
    jnz ?_3799
    push 1
    lea eax, [ecx+20H]
    pop edx
?_3797: cmp dword [eax], -1
    jnz ?_3798
    inc edx
    add eax, 8
    cmp edx, 1024
    jl ?_3797
?_3798: cmp edx, 1024
    jnz ?_3799
    push ecx
    call ?_3787
    pop ecx
?_3799: cmp esi, dword [?_5463]
    jz ?_3800
    cmp dword [ebp+8H], 0
    jg ?_3791
?_3800: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3801: mov eax, dword [esp+4H]
    mov edx, ?_5462
    push esi
    mov ecx, edx
?_3802: cmp eax, dword [ecx+10H]
    jbe ?_3803
    cmp eax, dword [ecx+14H]
    jc ?_3804
?_3803: mov ecx, dword [ecx]
    cmp ecx, edx
    jz ?_3805
    jmp ?_3802
?_3804: test al, 0FH
    jnz ?_3805
    mov esi, eax
    mov edx, 256
    and esi, 0FFFH
    cmp esi, edx
    jc ?_3805
    mov esi, dword [esp+0CH]
    mov dword [esi], ecx
    mov esi, dword [esp+10H]
    mov ecx, eax
    and cx, 0F000H
    sub eax, ecx
    mov dword [esi], ecx
    sub eax, edx
    pop esi
    sar eax, 4
    lea eax, [eax+ecx+8H]
    ret
?_3805: xor eax, eax
    pop esi
    ret
?_3806: mov eax, dword [esp+4H]
    mov ecx, dword [esp+8H]
    sub ecx, dword [eax+10H]
    sar ecx, 12
    lea eax, [eax+ecx*8+18H]
    mov ecx, dword [esp+0CH]
    movzx edx, byte [ecx]
    add dword [eax], edx
    and byte [ecx], 00H
    cmp dword [eax], 240
    mov dword [eax+4H], 241
    jnz ?_3807
    inc dword [?_5587]
    cmp dword [?_5587], 32
    jnz ?_3807
    push 16
    call ?_3790
    pop ecx
?_3807: ret
?_3808: push ebp
    mov ebp, esp
    push ecx
    push ecx
    push ebx
    push esi
    mov esi, dword [?_5466]
    push edi
?_3809: mov edx, dword [esi+10H]
    cmp edx, -1
    je ?_3816
    mov edi, dword [esi+8H]
    lea ecx, [esi+2018H]
    mov eax, edi
    sub eax, esi
    sub eax, 24
    sar eax, 3
    shl eax, 12
    add eax, edx
    cmp edi, ecx
    mov dword [ebp-4H], eax
    jnc ?_3812
?_3810: mov ecx, dword [edi]
    mov ebx, dword [ebp+8H]
    cmp ecx, ebx
    jl ?_3811
    cmp dword [edi+4H], ebx
    jbe ?_3811
    push ebx
    push ecx
    push eax
    call ?_3833
    add esp, 12
    test eax, eax
    jnz ?_3818
    mov eax, dword [ebp-4H]
    mov dword [edi+4H], ebx
?_3811: add edi, 8
    lea ecx, [esi+2018H]
    add eax, 4096
    cmp edi, ecx
    mov dword [ebp-4H], eax
    jc ?_3810
    jmp ?_3813
?_3812: mov ebx, dword [ebp+8H]
?_3813: mov eax, dword [esi+8H]
    mov ecx, dword [esi+10H]
    lea edi, [esi+18H]
    mov dword [ebp-8H], eax
    cmp edi, eax
    mov dword [ebp-4H], ecx
    jnc ?_3817
?_3814: mov eax, dword [edi]
    cmp eax, ebx
    jl ?_3815
    cmp dword [edi+4H], ebx
    jbe ?_3815
    push ebx
    push eax
    push dword [ebp-4H]
    call ?_3833
    add esp, 12
    test eax, eax
    jnz ?_3818
    mov dword [edi+4H], ebx
?_3815: add dword [ebp-4H], 4096
    add edi, 8
    cmp edi, dword [ebp-8H]
    jc ?_3814
    jmp ?_3817
?_3816: mov ebx, dword [ebp+8H]
?_3817: mov esi, dword [esi]
    cmp esi, dword [?_5466]
    jz ?_3819
    jmp ?_3809
?_3818: mov dword [?_5466], esi
    sub dword [edi], ebx
    mov dword [esi+8H], edi
    jmp ?_3832
?_3819: mov eax, ?_5462
    mov edi, eax
?_3820: cmp dword [edi+10H], -1
    jz ?_3821
    cmp dword [edi+0CH], 0
    jnz ?_3822
?_3821: mov edi, dword [edi]
    cmp edi, eax
    je ?_3830
    jmp ?_3820
?_3822: mov ebx, dword [edi+0CH]
    and dword [ebp-4H], 00H
    mov esi, ebx
    mov eax, ebx
    sub esi, edi
    sub esi, 24
    sar esi, 3
    shl esi, 12
    add esi, dword [edi+10H]
    cmp dword [ebx], -1
    jnz ?_3824
?_3823: cmp dword [ebp-4H], 16
    jge ?_3824
    add eax, 8
    inc dword [ebp-4H]
    cmp dword [eax], -1
    jz ?_3823
?_3824: mov eax, dword [ebp-4H]
    push 4
    shl eax, 12
    push 4096
    push eax
    push esi
    mov dword [ebp-8H], eax
    call near [imp_VirtualAlloc]
    cmp eax, esi
    jne ?_3831
    push 0
    push dword [ebp-8H]
    push esi
    call ?_4392
    mov edx, dword [ebp-4H]
    add esp, 12
    test edx, edx
    mov ecx, ebx
    jle ?_3826
    lea eax, [esi+4H]
    mov dword [ebp-4H], edx
?_3825: or byte [eax+0F4H], 0FFFFFFFFH
    lea edx, [eax+4H]
    mov dword [eax-4H], edx
    mov edx, 240
    mov dword [eax], edx
    mov dword [ecx], edx
    mov dword [ecx+4H], 241
    add eax, 4096
    add ecx, 8
    dec dword [ebp-4H]
    jnz ?_3825
?_3826: mov dword [?_5466], edi
    lea eax, [edi+2018H]
?_3827: cmp ecx, eax
    jnc ?_3829
    cmp dword [ecx], -1
    jz ?_3828
    add ecx, 8
    jmp ?_3827
?_3828: cmp ecx, eax
?_3829: sbb eax, eax
    and eax, ecx
    mov dword [edi+0CH], eax
    mov eax, dword [ebp+8H]
    mov byte [esi+8H], al
    mov dword [edi+8H], ebx
    sub dword [ebx], eax
    sub dword [esi+4H], eax
    lea ecx, [esi+eax+8H]
    lea eax, [esi+100H]
    mov dword [esi], ecx
    jmp ?_3832
?_3830: call ?_3774
    test eax, eax
    jz ?_3831
    mov ecx, dword [eax+10H]
    mov byte [ecx+8H], bl
    lea edx, [ecx+ebx+8H]
    mov dword [?_5466], eax
    mov dword [ecx], edx
    mov edx, 240
    sub edx, ebx
    mov dword [ecx+4H], edx
    movzx edx, bl
    sub dword [eax+18H], edx
    lea eax, [ecx+100H]
    jmp ?_3832
?_3831: xor eax, eax
?_3832: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3833: push ebp
    mov ebp, esp
    push ecx
    mov ecx, dword [ebp+8H]
    mov edx, dword [ebp+10H]
    push ebx
    push esi
    mov esi, dword [ecx+4H]
    push edi
    mov edi, dword [ecx]
    lea ebx, [ecx+0F8H]
    cmp esi, edx
    mov dword [ebp-4H], edi
    mov eax, edi
    mov dword [ebp+8H], ebx
    jc ?_3836
    lea eax, [edi+edx]
    mov byte [edi], dl
    cmp eax, ebx
    jnc ?_3834
    add dword [ecx], edx
    sub dword [ecx+4H], edx
    jmp ?_3835
?_3834: and dword [ecx+4H], 00H
    lea eax, [ecx+8H]
    mov dword [ecx], eax
?_3835: lea eax, [edi+8H]
    jmp ?_3856
?_3836: add esi, edi
    cmp byte [esi], 0
    jz ?_3837
    mov eax, esi
?_3837: lea esi, [eax+edx]
    cmp esi, ebx
    jnc ?_3845
?_3838: mov bl, byte [eax]
    test bl, bl
    jnz ?_3843
    push 1
    lea ebx, [eax+1H]
    pop esi
?_3839: cmp byte [ebx], 0
    jnz ?_3840
    inc ebx
    inc esi
    jmp ?_3839
?_3840: cmp esi, edx
    jnc ?_3848
    cmp eax, dword [ebp-4H]
    jnz ?_3841
    mov dword [ecx+4H], esi
    jmp ?_3842
?_3841: sub dword [ebp+0CH], esi
    cmp dword [ebp+0CH], edx
    jc ?_3857
?_3842: mov edi, dword [ebp-4H]
    mov eax, ebx
    jmp ?_3844
?_3843: movzx esi, bl
    add eax, esi
?_3844: lea esi, [eax+edx]
    cmp esi, dword [ebp+8H]
    jc ?_3838
?_3845: lea esi, [ecx+8H]
?_3846: cmp esi, edi
    jnc ?_3857
    lea eax, [esi+edx]
    cmp eax, dword [ebp+8H]
    jnc ?_3857
    mov al, byte [esi]
    test al, al
    jnz ?_3852
    push 1
    lea ebx, [esi+1H]
    pop eax
?_3847: cmp byte [ebx], 0
    jnz ?_3851
    inc ebx
    inc eax
    jmp ?_3847
?_3848: lea ebx, [eax+edx]
    cmp ebx, dword [ebp+8H]
    jnc ?_3849
    sub esi, edx
    mov dword [ecx], ebx
    mov dword [ecx+4H], esi
    jmp ?_3850
?_3849: and dword [ecx+4H], 00H
    lea esi, [ecx+8H]
    mov dword [ecx], esi
?_3850: mov byte [eax], dl
    add eax, 8
    jmp ?_3856
?_3851: cmp eax, edx
    jnc ?_3853
    sub dword [ebp+0CH], eax
    cmp dword [ebp+0CH], edx
    jc ?_3857
    mov esi, ebx
    jmp ?_3846
?_3852: movzx eax, al
    add esi, eax
    jmp ?_3846
?_3853: lea ebx, [esi+edx]
    cmp ebx, dword [ebp+8H]
    jnc ?_3854
    sub eax, edx
    mov dword [ecx], ebx
    mov dword [ecx+4H], eax
    jmp ?_3855
?_3854: and dword [ecx+4H], 00H
    lea eax, [ecx+8H]
    mov dword [ecx], eax
?_3855: mov byte [esi], dl
    lea eax, [esi+8H]
?_3856: imul ecx, ecx, 15
    shl eax, 4
    sub eax, ecx
    jmp ?_3858
?_3857: xor eax, eax
?_3858: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3859: push ebp
    mov ebp, esp
    push ecx
    mov edx, dword [ebp+10H]
    push ebx
    mov ebx, dword [ebp+0CH]
    push esi
    movzx ecx, byte [edx]
    push edi
    mov edi, dword [ebp+8H]
    and dword [ebp-4H], 00H
    mov eax, ebx
    sub eax, dword [edi+10H]
    sar eax, 12
    cmp ecx, dword [ebp+14H]
    lea edi, [edi+eax*8+18H]
    jbe ?_3860
    mov eax, dword [ebp+14H]
    sub ecx, eax
    mov byte [edx], al
    add dword [edi], ecx
    mov dword [edi+4H], 241
    jmp ?_3868
?_3860: jnc ?_3869
    mov eax, dword [ebp+14H]
    lea esi, [edx+eax]
    lea eax, [ebx+0F8H]
    cmp eax, esi
    jc ?_3869
    lea eax, [ecx+edx]
?_3861: cmp eax, esi
    jnc ?_3863
    cmp byte [eax], 0
    jnz ?_3862
    inc eax
    jmp ?_3861
?_3862: cmp eax, esi
?_3863: jnz ?_3869
    mov al, byte [ebp+14H]
    mov byte [edx], al
    mov eax, dword [ebx]
    cmp edx, eax
    ja ?_3867
    cmp esi, eax
    jbe ?_3867
    lea eax, [ebx+0F8H]
    cmp esi, eax
    jnc ?_3866
    xor eax, eax
    mov dword [ebx], esi
    cmp byte [esi], al
    jnz ?_3865
?_3864: inc eax
    cmp byte [esi+eax], 0
    jz ?_3864
?_3865: mov dword [ebx+4H], eax
    jmp ?_3867
?_3866: and dword [ebx+4H], 00H
    lea eax, [ebx+8H]
    mov dword [ebx], eax
?_3867: sub ecx, dword [ebp+14H]
    add dword [edi], ecx
?_3868: mov dword [ebp-4H], 1
?_3869: mov eax, dword [ebp-4H]
    pop edi
    pop esi
    pop ebx
    leave
    ret
ALIGN 4
?_3870: push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    push ebp
    push 0
    push 0
    push ?_3871
    push dword [ebp+8H]
    call RtlUnwind
?_3871: pop ebp
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_3872: mov ecx, dword [esp+4H]
    test dword [ecx+4H], 6H
    mov eax, 1
    jz ?_3873
    mov eax, dword [esp+8H]
    mov edx, dword [esp+10H]
    mov dword [edx], eax
    mov eax, 3
?_3873: ret
?_3874: push ebx
    push esi
    push edi
    mov eax, dword [esp+10H]
    push eax
    push -2
    push ?_3872
    push dword [fs:0H]
    mov dword [fs:0H], esp
?_3875: mov eax, dword [esp+20H]
    mov ebx, dword [eax+8H]
    mov esi, dword [eax+0CH]
    cmp esi, -1
    jz ?_3877
    cmp esi, dword [esp+24H]
    jz ?_3877
    lea esi, [esi+esi*2]
    mov ecx, dword [ebx+esi*4]
    mov dword [esp+8H], ecx
    mov dword [eax+0CH], ecx
    cmp dword [ebx+esi*4+4H], 0
    jnz ?_3876
    push 257
    mov eax, dword [ebx+esi*4+8H]
    call ?_3879
    call near [ebx+esi*4+8H]
?_3876: jmp ?_3875
?_3877:
    pop dword [fs:0H]
    add esp, 12
    pop edi
    pop esi
    pop ebx
    ret
    xor eax, eax
    mov ecx, dword [fs:0H]
    cmp dword [ecx+4H], ?_3872
    jnz ?_3878
    mov edx, dword [ecx+0CH]
    mov edx, dword [edx+0CH]
    cmp dword [ecx+8H], edx
    jnz ?_3878
    mov eax, 1
?_3878: ret
    push ebx
    push ecx
    mov ebx, ?_5468
    jmp ?_3880
?_3879: push ebx
    push ecx
    mov ebx, ?_5468
    mov ecx, dword [ebp+8H]
?_3880: mov dword [ebx+8H], ecx
    mov dword [ebx+4H], eax
    mov dword [ebx+0CH], ebp
    pop ecx
    pop ebx
    ret 4
ALIGN 4
    push esi
    inc ebx
    xor dh, byte [eax]
    pop eax
    inc ebx
    xor byte [eax], dh
?_3881: push ebp
    mov ebp, esp
    sub esp, 8
    push ebx
    push esi
    push edi
    push ebp
    cld
    mov ebx, dword [ebp+0CH]
    mov eax, dword [ebp+8H]
    test dword [eax+4H], 6H
    jne ?_3886
    mov dword [ebp-8H], eax
    mov eax, dword [ebp+10H]
    mov dword [ebp-4H], eax
    lea eax, [ebp-8H]
    mov dword [ebx-4H], eax
    mov esi, dword [ebx+0CH]
    mov edi, dword [ebx+8H]
?_3882: cmp esi, -1
    jz ?_3885
    lea ecx, [esi+esi*2]
    cmp dword [edi+ecx*4+4H], 0
    jz ?_3883
    push esi
    push ebp
    lea ebp, [ebx+10H]
    call near [edi+ecx*4+4H]
    pop ebp
    pop esi
    mov ebx, dword [ebp+0CH]
    or eax, eax
    jz ?_3883
    js ?_3884
    mov edi, dword [ebx+8H]
    push ebx
    call ?_3870
    add esp, 4
    lea ebp, [ebx+10H]
    push esi
    push ebx
    call ?_3874
    add esp, 8
    lea ecx, [esi+esi*2]
    push 1
    mov eax, dword [edi+ecx*4+8H]
    call ?_3879
    mov eax, dword [edi+ecx*4]
    mov dword [ebx+0CH], eax
    call near [edi+ecx*4+8H]
?_3883: mov edi, dword [ebx+8H]
    lea ecx, [esi+esi*2]
    mov esi, dword [edi+ecx*4]
    jmp ?_3882
?_3884: mov eax, 0
    jmp ?_3887
?_3885: mov eax, 1
    jmp ?_3887
?_3886: push ebp
    lea ebp, [ebx+10H]
    push -1
    push ebx
    call ?_3874
    add esp, 8
    pop ebp
    mov eax, 1
?_3887: pop ebp
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
    push ebp
    mov ecx, dword [esp+8H]
    mov ebp, dword [ecx]
    mov eax, dword [ecx+1CH]
    push eax
    mov eax, dword [ecx+18H]
    push eax
    call ?_3874
    add esp, 8
    pop ebp
    ret 4
?_3888: push esi
    mov esi, dword [esp+8H]
    cmp esi, dword [?_5811]
    jnc ?_3889
    mov ecx, esi
    mov eax, esi
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    test byte [ecx+eax*4+4H], 01H
    jz ?_3889
    push edi
    push esi
    call ?_4220
    push dword [esp+18H]
    push dword [esp+18H]
    push esi
    call ?_3890
    push esi
    mov edi, eax
    call ?_4223
    add esp, 20
    mov eax, edi
    pop edi
    pop esi
    ret
?_3889: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_3890: push ebp
    mov ebp, esp
    sub esp, 1044
    push ebx
    push esi
    push edi
    xor edi, edi
    cmp dword [ebp+10H], edi
    mov dword [ebp-8H], edi
    mov dword [ebp-10H], edi
    jnz ?_3892
?_3891: xor eax, eax
    jmp ?_3908
?_3892: mov eax, dword [ebp+8H]
    sar eax, 5
    lea ebx, [?_5809+eax*4]
    mov eax, dword [ebp+8H]
    and eax, 1FH
    lea esi, [eax+eax*8]
    mov eax, dword [ebx]
    shl esi, 2
    test byte [eax+esi+4H], 20H
    jz ?_3893
    push 2
    push edi
    push dword [ebp+8H]
    call ?_3577
    add esp, 12
?_3893: mov eax, dword [ebx]
    add eax, esi
    test byte [eax+4H], 0FFFFFF80H
    je ?_3901
    mov eax, dword [ebp+0CH]
    cmp dword [ebp+10H], edi
    mov dword [ebp-4H], eax
    mov dword [ebp+8H], edi
    jbe ?_3905
?_3894: lea eax, [ebp-414H]
?_3895: mov ecx, dword [ebp-4H]
    sub ecx, dword [ebp+0CH]
    cmp ecx, dword [ebp+10H]
    jnc ?_3897
    mov ecx, dword [ebp-4H]
    inc dword [ebp-4H]
    mov cl, byte [ecx]
    cmp cl, 10
    jnz ?_3896
    inc dword [ebp-10H]
    mov byte [eax], 13
    inc eax
?_3896: mov byte [eax], cl
    inc eax
    mov ecx, eax
    lea edx, [ebp-414H]
    sub ecx, edx
    cmp ecx, 1024
    jl ?_3895
?_3897: mov edi, eax
    lea eax, [ebp-414H]
    sub edi, eax
    lea eax, [ebp-0CH]
    push 0
    push eax
    lea eax, [ebp-414H]
    push edi
    push eax
    mov eax, dword [ebx]
    push dword [eax+esi]
    call near [imp_WriteFile]
    test eax, eax
    jz ?_3900
    mov eax, dword [ebp-0CH]
    add dword [ebp-8H], eax
    cmp eax, edi
    jl ?_3898
    mov eax, dword [ebp-4H]
    sub eax, dword [ebp+0CH]
    cmp eax, dword [ebp+10H]
    jc ?_3894
?_3898: xor edi, edi
?_3899: mov eax, dword [ebp-8H]
    cmp eax, edi
    jne ?_3907
    cmp dword [ebp+8H], edi
    jz ?_3905
    push 5
    pop esi
    cmp dword [ebp+8H], esi
    jnz ?_3903
    call ?_3107
    mov dword [eax], 9
    call ?_3108
    mov dword [eax], esi
    jmp ?_3904
?_3900: call near [imp_GetLastError]
    mov dword [ebp+8H], eax
    jmp ?_3898
?_3901: lea ecx, [ebp-0CH]
    push edi
    push ecx
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [eax]
    call near [imp_WriteFile]
    test eax, eax
    jz ?_3902
    mov eax, dword [ebp-0CH]
    mov dword [ebp+8H], edi
    mov dword [ebp-8H], eax
    jmp ?_3899
?_3902: call near [imp_GetLastError]
    mov dword [ebp+8H], eax
    jmp ?_3899
?_3903: push dword [ebp+8H]
    call ?_3102
    pop ecx
?_3904: or eax, 0FFFFFFFFH
    jmp ?_3908
?_3905: mov eax, dword [ebx]
    test byte [eax+esi+4H], 40H
    jz ?_3906
    mov eax, dword [ebp+0CH]
    cmp byte [eax], 26
    je ?_3891
?_3906: call ?_3107
    mov dword [eax], 28
    call ?_3108
    mov dword [eax], edi
    jmp ?_3904
?_3907: sub eax, dword [ebp-10H]
?_3908: pop edi
    pop esi
    pop ebx
    leave
    ret
ALIGN 16
?_3909: push ebp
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
    jbe ?_3910
    cmp edi, eax
    jc ?_3932
?_3910: test edi, 3H
    jnz ?_3911
    shr ecx, 2
    and edx, 03H
    cmp ecx, 8
    jc ?_3913
    rep movsd
    jmp near [?_3927+edx*4]
?_3911: mov eax, edi
    mov edx, 3
    sub ecx, 4
    jc ?_3912
    and eax, 03H
    add ecx, eax
    jmp near [?_3914+eax*4]
?_3912: jmp near [?_3928+ecx*4]
ALIGN 4
?_3913:
    jmp near [?_3918+ecx*4]
ALIGN 4
    dd ?_3915
    dd ?_3916
    db 10H
    dd ?_3917
?_3915: and edx, ecx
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
    jc ?_3913
    rep movsd
    jmp near [?_3927+edx*4]
ALIGN 4
?_3916: and edx, ecx
    mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    shr ecx, 2
    mov byte [edi+1H], al
    add esi, 2
    add edi, 2
    cmp ecx, 8
    jc ?_3913
    rep movsd
    jmp near [?_3927+edx*4]
ALIGN 8
?_3917: and edx, ecx
    mov al, byte [esi]
    mov byte [edi], al
    inc esi
    shr ecx, 2
    inc edi
    cmp ecx, 8
    jc ?_3913
    rep movsd
    jmp near [?_3927+edx*4]
ALIGN 4
?_3918:
    dd ?_3926
    dd ?_3925
    dd ?_3924
    dd ?_3923
    dd ?_3922
    dd ?_3921
    dd ?_3920
    dd ?_3919
?_3919: mov eax, dword [esi+ecx*4-1CH]
    mov dword [edi+ecx*4-1CH], eax
?_3920: mov eax, dword [esi+ecx*4-18H]
    mov dword [edi+ecx*4-18H], eax
?_3921: mov eax, dword [esi+ecx*4-14H]
    mov dword [edi+ecx*4-14H], eax
?_3922: mov eax, dword [esi+ecx*4-10H]
    mov dword [edi+ecx*4-10H], eax
?_3923: mov eax, dword [esi+ecx*4-0CH]
    mov dword [edi+ecx*4-0CH], eax
?_3924: mov eax, dword [esi+ecx*4-8H]
    mov dword [edi+ecx*4-8H], eax
?_3925: mov eax, dword [esi+ecx*4-4H]
    mov dword [edi+ecx*4-4H], eax
    lea eax, [ecx*4]
    add esi, eax
    add edi, eax
?_3926: jmp near [?_3927+edx*4]
ALIGN 8
?_3927:
    dd ?_3928
    dd ?_3929
    dd ?_3930
    dd ?_3931
?_3928: mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3929: mov al, byte [esi]
    mov byte [edi], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 4
?_3930: mov al, byte [esi]
    mov byte [edi], al
    mov al, byte [esi+1H]
    mov byte [edi+1H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3931: mov al, byte [esi]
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
?_3932: lea esi, [ecx+esi-4H]
    lea edi, [ecx+edi-4H]
    test edi, 3H
    jnz ?_3934
    shr ecx, 2
    and edx, 03H
    cmp ecx, 8
    jc ?_3933
    std
    rep movsd
    cld
    jmp near [?_3949+edx*4]
ALIGN 8
?_3933: neg ecx
    jmp near [?_3940+ecx*4]
ALIGN 4
?_3934: mov eax, edi
    mov edx, 3
    cmp ecx, 4
    jc ?_3935
    and eax, 03H
    sub ecx, eax
    jmp near [?_3936+eax*4]
?_3935:
    jmp near [?_3949+ecx*4]
ALIGN 4
    dd ?_3937
    dd ?_3938
    dd ?_3939
?_3937: mov al, byte [esi+3H]
    and edx, ecx
    mov byte [edi+3H], al
    dec esi
    shr ecx, 2
    dec edi
    cmp ecx, 8
    jc ?_3933
    std
    rep movsd
    cld
    jmp near [?_3949+edx*4]
ALIGN 8
?_3938: mov al, byte [esi+3H]
    and edx, ecx
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    shr ecx, 2
    mov byte [edi+2H], al
    sub esi, 2
    sub edi, 2
    cmp ecx, 8
    jc ?_3933
    std
    rep movsd
    cld
    jmp near [?_3949+edx*4]
ALIGN 8
?_3939: mov al, byte [esi+3H]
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
    jc ?_3933
    std
    rep movsd
    cld
    jmp near [?_3949+edx*4]
    db 8DH, 49H, 00H
    dd ?_3941
    dd ?_3942
    dd ?_3943
    dd ?_3944
    dd ?_3945
    dd ?_3946
    dd ?_3947
?_3940:
    dd ?_3948
?_3941: mov eax, dword [esi+ecx*4+1CH]
    mov dword [edi+ecx*4+1CH], eax
?_3942: mov eax, dword [esi+ecx*4+18H]
    mov dword [edi+ecx*4+18H], eax
?_3943: mov eax, dword [esi+ecx*4+14H]
    mov dword [edi+ecx*4+14H], eax
?_3944: mov eax, dword [esi+ecx*4+10H]
    mov dword [edi+ecx*4+10H], eax
?_3945: mov eax, dword [esi+ecx*4+0CH]
    mov dword [edi+ecx*4+0CH], eax
?_3946: mov eax, dword [esi+ecx*4+8H]
    mov dword [edi+ecx*4+8H], eax
?_3947: mov eax, dword [esi+ecx*4+4H]
    mov dword [edi+ecx*4+4H], eax
    lea eax, [ecx*4]
    add esi, eax
    add edi, eax
?_3948: jmp near [?_3949+edx*4]
ALIGN 8
?_3949:
    dd ?_3950
    dd ?_3951
    dd ?_3952
    dd ?_3953
?_3950: mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3951: mov al, byte [esi+3H]
    mov byte [edi+3H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 8
?_3952: mov al, byte [esi+3H]
    mov byte [edi+3H], al
    mov al, byte [esi+2H]
    mov byte [edi+2H], al
    mov eax, dword [ebp+8H]
    pop esi
    pop edi
    leave
    ret
ALIGN 4
?_3953: mov al, byte [esi+3H]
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
?_3954: push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+0CH]
    test al, 0FFFFFF83H
    je ?_3963
    test al, 40H
    jne ?_3963
    test al, 02H
    jz ?_3955
    or al, 20H
    mov dword [esi+0CH], eax
    jmp ?_3963
?_3955: or al, 01H
    test ax, 10CH
    mov dword [esi+0CH], eax
    jnz ?_3956
    push esi
    call ?_4263
    pop ecx
    jmp ?_3957
?_3956: mov eax, dword [esi+8H]
    mov dword [esi], eax
?_3957: push dword [esi+18H]
    push dword [esi+8H]
    push dword [esi+10H]
    call ?_3964
    add esp, 12
    mov dword [esi+4H], eax
    test eax, eax
    jz ?_3962
    cmp eax, -1
    jz ?_3962
    mov edx, dword [esi+0CH]
    test dl, 0FFFFFF82H
    jnz ?_3960
    mov ecx, dword [esi+10H]
    push edi
    cmp ecx, -1
    jz ?_3958
    mov edi, ecx
    sar edi, 5
    and ecx, 1FH
    mov edi, dword [?_5809+edi*4]
    lea ecx, [ecx+ecx*8]
    lea edi, [edi+ecx*4]
    jmp ?_3959
?_3958: mov edi, ?_5455
?_3959: mov cl, byte [edi+4H]
    pop edi
    and cl, 0FFFFFF82H
    cmp cl, -126
    jnz ?_3960
    or dh, 20H
    mov dword [esi+0CH], edx
?_3960: cmp dword [esi+18H], 512
    jnz ?_3961
    mov ecx, dword [esi+0CH]
    test cl, 08H
    jz ?_3961
    test ch, 04H
    jnz ?_3961
    mov dword [esi+18H], 4096
?_3961: mov ecx, dword [esi]
    dec eax
    mov dword [esi+4H], eax
    movzx eax, byte [ecx]
    inc ecx
    mov dword [esi], ecx
    pop esi
    ret
?_3962: neg eax
    sbb eax, eax
    and eax, 10H
    add eax, 16
    or dword [esi+0CH], eax
    and dword [esi+4H], 00H
?_3963: or eax, 0FFFFFFFFH
    pop esi
    ret
?_3964: push esi
    mov esi, dword [esp+8H]
    cmp esi, dword [?_5811]
    jnc ?_3965
    mov ecx, esi
    mov eax, esi
    sar ecx, 5
    and eax, 1FH
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [eax+eax*8]
    test byte [ecx+eax*4+4H], 01H
    jz ?_3965
    push edi
    push esi
    call ?_4220
    push dword [esp+18H]
    push dword [esp+18H]
    push esi
    call ?_3966
    push esi
    mov edi, eax
    call ?_4223
    add esp, 20
    mov eax, edi
    pop edi
    pop esi
    ret
?_3965: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_3966: push ebp
    mov ebp, esp
    sub esp, 12
    and dword [ebp-8H], 00H
    cmp dword [ebp+10H], 0
    push ebx
    mov ebx, dword [ebp+0CH]
    push esi
    push edi
    mov edx, ebx
    je ?_3987
    mov eax, dword [ebp+8H]
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    lea esi, [eax+eax*8]
    mov eax, dword [?_5809+ecx*4]
    lea edi, [?_5809+ecx*4]
    shl esi, 2
    add eax, esi
    mov cl, byte [eax+4H]
    test cl, 02H
    jne ?_3987
    test cl, 48H
    jz ?_3967
    mov al, byte [eax+5H]
    cmp al, 10
    jz ?_3967
    dec dword [ebp+10H]
    mov byte [ebx], al
    mov eax, dword [edi]
    lea edx, [ebx+1H]
    mov dword [ebp-8H], 1
    mov byte [eax+esi+5H], 10
?_3967: lea eax, [ebp-0CH]
    push 0
    push eax
    mov eax, dword [edi]
    push dword [ebp+10H]
    push edx
    push dword [eax+esi]
    call near [imp_ReadFile]
    test eax, eax
    jnz ?_3970
    call near [imp_GetLastError]
    push 5
    pop esi
    cmp eax, esi
    jnz ?_3968
    call ?_3107
    mov dword [eax], 9
    call ?_3108
    mov dword [eax], esi
    jmp ?_3969
?_3968: cmp eax, 109
    je ?_3987
    push eax
    call ?_3102
    pop ecx
?_3969: or eax, 0FFFFFFFFH
    jmp ?_3988
?_3970: mov eax, dword [edi]
    mov edx, dword [ebp-0CH]
    add dword [ebp-8H], edx
    lea ecx, [eax+esi+4H]
    mov al, byte [eax+esi+4H]
    test al, 0FFFFFF80H
    je ?_3986
    test edx, edx
    jz ?_3971
    cmp byte [ebx], 10
    jnz ?_3971
    or al, 04H
    jmp ?_3972
?_3971: and al, 0FFFFFFFBH
?_3972: mov byte [ecx], al
    mov eax, dword [ebp+0CH]
    mov ecx, dword [ebp-8H]
    mov dword [ebp+10H], eax
    add ecx, eax
    cmp eax, ecx
    mov dword [ebp-8H], ecx
    jnc ?_3985
?_3973: mov eax, dword [ebp+10H]
    mov al, byte [eax]
    cmp al, 26
    je ?_3984
    cmp al, 13
    jz ?_3974
    mov byte [ebx], al
    inc ebx
    inc dword [ebp+10H]
    jmp ?_3983
?_3974: dec ecx
    cmp dword [ebp+10H], ecx
    jnc ?_3976
    mov eax, dword [ebp+10H]
    inc eax
    cmp byte [eax], 10
    jnz ?_3975
    add dword [ebp+10H], 2
    jmp ?_3979
?_3975: mov byte [ebx], 13
    inc ebx
    mov dword [ebp+10H], eax
    jmp ?_3983
?_3976: lea eax, [ebp-0CH]
    push 0
    push eax
    inc dword [ebp+10H]
    lea eax, [ebp-1H]
    push 1
    push eax
    mov eax, dword [edi]
    push dword [eax+esi]
    call near [imp_ReadFile]
    test eax, eax
    jnz ?_3977
    call near [imp_GetLastError]
    test eax, eax
    jnz ?_3981
?_3977: cmp dword [ebp-0CH], 0
    jz ?_3981
    mov eax, dword [edi]
    test byte [eax+esi+4H], 48H
    jz ?_3978
    mov al, byte [ebp-1H]
    cmp al, 10
    jz ?_3979
    mov byte [ebx], 13
    mov ecx, dword [edi]
    inc ebx
    mov byte [ecx+esi+5H], al
    jmp ?_3983
?_3978: cmp ebx, dword [ebp+0CH]
    jnz ?_3980
    cmp byte [ebp-1H], 10
    jnz ?_3980
?_3979: mov byte [ebx], 10
    jmp ?_3982
?_3980: push 1
    push -1
    push dword [ebp+8H]
    call ?_3577
    add esp, 12
    cmp byte [ebp-1H], 10
    jz ?_3983
?_3981: mov byte [ebx], 13
?_3982: inc ebx
?_3983: mov ecx, dword [ebp-8H]
    cmp dword [ebp+10H], ecx
    jc ?_3973
    jmp ?_3985
?_3984: mov eax, dword [edi]
    lea esi, [eax+esi+4H]
    mov al, byte [esi]
    test al, 40H
    jnz ?_3985
    or al, 02H
    mov byte [esi], al
?_3985: sub ebx, dword [ebp+0CH]
    mov dword [ebp-8H], ebx
?_3986: mov eax, dword [ebp-8H]
    jmp ?_3988
?_3987: xor eax, eax
?_3988: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3989: push ebx
    mov ebx, dword [esp+8H]
    cmp ebx, dword [?_5811]
    push esi
    push edi
    jnc ?_3994
    mov eax, ebx
    sar eax, 5
    lea edi, [?_5809+eax*4]
    mov eax, ebx
    and eax, 1FH
    lea esi, [eax+eax*8]
    mov eax, dword [edi]
    shl esi, 2
    test byte [eax+esi+4H], 01H
    jz ?_3994
    push ebx
    call ?_4220
    mov eax, dword [edi]
    pop ecx
    test byte [eax+esi+4H], 01H
    jz ?_3992
    push ebx
    call ?_4218
    pop ecx
    push eax
    call near [imp_FlushFileBuffers]
    test eax, eax
    jnz ?_3990
    call near [imp_GetLastError]
    mov esi, eax
    jmp ?_3991
?_3990: xor esi, esi
?_3991: test esi, esi
    jz ?_3993
    call ?_3108
    mov dword [eax], esi
?_3992: call ?_3107
    mov dword [eax], 9
    or esi, 0FFFFFFFFH
?_3993: push ebx
    call ?_4223
    pop ecx
    mov eax, esi
    jmp ?_3995
?_3994: call ?_3107
    mov dword [eax], 9
    or eax, 0FFFFFFFFH
?_3995: pop edi
    pop esi
    pop ebx
    ret
?_3996: push 196608
    push 65536
    call ?_4399
    pop ecx
    pop ecx
    ret
?_3997: push ebp
    mov ebp, esp
    sub esp, 24
    fld qword [?_4962]
    fstp qword [ebp-8H]
    fld qword [?_4961]
    fstp qword [ebp-10H]
    fld qword [ebp-10H]
    fdiv qword [ebp-8H]
    fmul qword [ebp-8H]
    fsubr qword [ebp-10H]
    fstp qword [ebp-18H]
    fld qword [ebp-18H]
    fcomp qword [?_4938]
    fnstsw ax
    sahf
    jbe ?_3998
    push 1
    pop eax
    leave
    ret
?_3998: xor eax, eax
    leave
    ret
?_3999: push ?_4964
    call near [imp_GetModuleHandleA]
    test eax, eax
    jz ?_4000
    push ?_4963
    push eax
    call near [imp_GetProcAddress]
    test eax, eax
    jz ?_4000
    push 0
    call eax
    ret
?_4000:
    jmp ?_3997
?_4001: push esi
    mov esi, dword [esp+8H]
    movsx eax, byte [esi]
    push eax
    call ?_4426
    cmp eax, 101
    pop ecx
    jz ?_4005
?_4002: inc esi
    cmp dword [?_5477], 1
    jle ?_4003
    movsx eax, byte [esi]
    push 4
    push eax
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4004
?_4003: movsx eax, byte [esi]
    mov ecx, dword [?_5475]
    mov al, byte [ecx+eax*2]
    and eax, 04H
?_4004: test eax, eax
    jnz ?_4002
?_4005: mov cl, byte [?_5478]
    mov al, byte [esi]
    mov byte [esi], cl
    inc esi
?_4006: mov cl, byte [esi]
    mov byte [esi], al
    mov al, cl
    mov cl, byte [esi]
    inc esi
    test cl, cl
    jnz ?_4006
    pop esi
    ret
?_4007: mov eax, dword [esp+4H]
    mov dl, byte [?_5478]
    mov cl, byte [eax]
    test cl, cl
    jz ?_4009
?_4008: cmp cl, dl
    jz ?_4009
    mov cl, byte [eax+1H]
    inc eax
    test cl, cl
    jnz ?_4008
?_4009: mov cl, byte [eax]
    inc eax
    test cl, cl
    jz ?_4014
?_4010: mov cl, byte [eax]
    test cl, cl
    jz ?_4011
    cmp cl, 101
    jz ?_4011
    cmp cl, 69
    jz ?_4011
    inc eax
    jmp ?_4010
?_4011: mov ecx, eax
?_4012: dec eax
    cmp byte [eax], 48
    jz ?_4012
    cmp byte [eax], dl
    jnz ?_4013
    dec eax
?_4013: mov dl, byte [ecx]
    inc eax
    inc ecx
    test dl, dl
    mov byte [eax], dl
    jnz ?_4013
?_4014: ret
?_4015: mov eax, dword [esp+4H]
    fld qword [eax]
    fcomp qword [?_4909]
    fnstsw ax
    sahf
    jc ?_4016
    push 1
    pop eax
    ret
?_4016: xor eax, eax
    ret
?_4017: push ebp
    mov ebp, esp
    push ecx
    push ecx
    cmp dword [ebp+8H], 0
    push dword [ebp+10H]
    jz ?_4018
    lea eax, [ebp-8H]
    push eax
    call ?_4479
    mov eax, dword [ebp+0CH]
    pop ecx
    pop ecx
    mov ecx, dword [ebp-8H]
    mov dword [eax], ecx
    mov ecx, dword [ebp-4H]
    mov dword [eax+4H], ecx
    leave
    ret
?_4018: lea eax, [ebp+10H]
    push eax
    call ?_4480
    mov eax, dword [ebp+0CH]
    pop ecx
    pop ecx
    mov ecx, dword [ebp+10H]
    mov dword [eax], ecx
    leave
    ret
?_4019: push ebp
    mov ebp, esp
    sub esp, 40
    lea eax, [ebp-28H]
    push esi
    push eax
    lea eax, [ebp-10H]
    push eax
    mov eax, dword [ebp+8H]
    push ecx
    push ecx
    fld qword [eax]
    fstp qword [esp]
    call ?_4491
    mov esi, dword [ebp+10H]
    lea eax, [ebp-10H]
    push eax
    mov edx, dword [ebp+0CH]
    lea eax, [esi+1H]
    push eax
    xor eax, eax
    cmp dword [ebp-10H], 45
    sete al
    xor ecx, ecx
    test esi, esi
    setg cl
    add edx, eax
    add ecx, edx
    push ecx
    call ?_4481
    lea eax, [ebp-10H]
    push 0
    push eax
    push dword [ebp+14H]
    push esi
    push dword [ebp+0CH]
    call ?_4020
    mov eax, dword [ebp+0CH]
    add esp, 48
    pop esi
    leave
    ret
?_4020: push ebp
    mov ebp, esp
    push ebx
    xor ebx, ebx
    cmp byte [ebp+18H], bl
    push esi
    mov esi, dword [ebp+14H]
    push edi
    mov edi, dword [ebp+8H]
    jz ?_4021
    xor eax, eax
    cmp dword [ebp+0CH], ebx
    setg al
    push eax
    xor eax, eax
    cmp dword [esi], 45
    sete al
    add eax, edi
    push eax
    call ?_4048
    pop ecx
    pop ecx
?_4021: cmp dword [esi], 45
    mov eax, edi
    jnz ?_4022
    mov byte [edi], 45
    lea eax, [edi+1H]
?_4022: cmp dword [ebp+0CH], ebx
    jle ?_4023
    mov dl, byte [eax+1H]
    lea ecx, [eax+1H]
    mov byte [eax], dl
    mov eax, ecx
    mov cl, byte [?_5478]
    mov byte [eax], cl
?_4023: xor ecx, ecx
    cmp byte [ebp+18H], bl
    push ?_4965
    sete cl
    add ecx, eax
    add ecx, dword [ebp+0CH]
    push ecx
    call ?_4074
    cmp dword [ebp+10H], ebx
    pop ecx
    pop ecx
    mov ecx, eax
    jz ?_4024
    mov byte [ecx], 69
?_4024: mov eax, dword [esi+0CH]
    inc ecx
    cmp byte [eax], 48
    jz ?_4028
    mov ebx, dword [esi+4H]
    dec ebx
    jns ?_4025
    neg ebx
    mov byte [ecx], 45
?_4025: inc ecx
    cmp ebx, 100
    jl ?_4026
    mov eax, ebx
    push 100
    cdq
    pop esi
    idiv esi
    add byte [ecx], al
    mov eax, ebx
    cdq
    idiv esi
    mov ebx, edx
?_4026: inc ecx
    cmp ebx, 10
    jl ?_4027
    mov eax, ebx
    push 10
    cdq
    pop esi
    idiv esi
    add byte [ecx], al
    mov eax, ebx
    cdq
    idiv esi
    mov ebx, edx
?_4027: add byte [ecx+1H], bl
?_4028: mov eax, edi
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret
?_4029: push ebp
    mov ebp, esp
    sub esp, 40
    lea eax, [ebp-28H]
    push esi
    push eax
    lea eax, [ebp-10H]
    push eax
    mov eax, dword [ebp+8H]
    push ecx
    push ecx
    fld qword [eax]
    fstp qword [esp]
    call ?_4491
    mov esi, dword [ebp+10H]
    lea eax, [ebp-10H]
    push eax
    mov eax, dword [ebp-0CH]
    add eax, esi
    push eax
    xor eax, eax
    cmp dword [ebp-10H], 45
    sete al
    add eax, dword [ebp+0CH]
    push eax
    call ?_4481
    lea eax, [ebp-10H]
    push 0
    push eax
    push esi
    push dword [ebp+0CH]
    call ?_4030
    mov eax, dword [ebp+0CH]
    add esp, 44
    pop esi
    leave
    ret
?_4030: push ebp
    mov ebp, esp
    push ebx
    push esi
    mov esi, dword [ebp+10H]
    mov ebx, dword [ebp+8H]
    push edi
    mov eax, dword [esi+4H]
    dec eax
    cmp byte [ebp+14H], 0
    jz ?_4031
    cmp eax, dword [ebp+0CH]
    jnz ?_4031
    xor ecx, ecx
    cmp dword [esi], 45
    sete cl
    add ecx, eax
    add ecx, ebx
    mov eax, ecx
    mov byte [eax], 48
    and byte [eax+1H], 00H
?_4031: cmp dword [esi], 45
    mov edi, ebx
    jnz ?_4032
    mov byte [ebx], 45
    lea edi, [ebx+1H]
?_4032: mov eax, dword [esi+4H]
    test eax, eax
    jg ?_4033
    push 1
    push edi
    call ?_4048
    pop ecx
    mov byte [edi], 48
    pop ecx
    inc edi
    jmp ?_4034
?_4033: add edi, eax
?_4034: cmp dword [ebp+0CH], 0
    jle ?_4038
    push 1
    push edi
    call ?_4048
    mov al, byte [?_5478]
    pop ecx
    mov byte [edi], al
    mov esi, dword [esi+4H]
    inc edi
    pop ecx
    test esi, esi
    jge ?_4038
    cmp byte [ebp+14H], 0
    jz ?_4035
    neg esi
    jmp ?_4036
?_4035: neg esi
    cmp dword [ebp+0CH], esi
    jl ?_4037
?_4036: mov dword [ebp+0CH], esi
?_4037: push dword [ebp+0CH]
    push edi
    call ?_4048
    push dword [ebp+0CH]
    push 48
    push edi
    call ?_4392
    add esp, 20
?_4038: pop edi
    mov eax, ebx
    pop esi
    pop ebx
    pop ebp
    ret
?_4039: push ebp
    mov ebp, esp
    sub esp, 40
    push ebx
    push esi
    lea eax, [ebp-28H]
    push edi
    push eax
    lea eax, [ebp-10H]
    push eax
    mov eax, dword [ebp+8H]
    push ecx
    push ecx
    fld qword [eax]
    fstp qword [esp]
    call ?_4491
    mov eax, dword [ebp-0CH]
    mov ebx, dword [ebp+10H]
    lea esi, [eax-1H]
    xor eax, eax
    cmp dword [ebp-10H], 45
    sete al
    add eax, dword [ebp+0CH]
    mov edi, eax
    lea eax, [ebp-10H]
    push eax
    push ebx
    push edi
    call ?_4481
    mov eax, dword [ebp-0CH]
    add esp, 28
    dec eax
    cmp esi, eax
    setl cl
    cmp eax, -4
    jl ?_4042
    cmp eax, ebx
    jge ?_4042
    test cl, cl
    jz ?_4041
?_4040: mov al, byte [edi]
    inc edi
    test al, al
    jnz ?_4040
    and byte [edi-2H], al
?_4041: lea eax, [ebp-10H]
    push 1
    push eax
    push ebx
    push dword [ebp+0CH]
    call ?_4030
    add esp, 16
    jmp ?_4043
?_4042: lea eax, [ebp-10H]
    push 1
    push eax
    push dword [ebp+14H]
    push ebx
    push dword [ebp+0CH]
    call ?_4020
    add esp, 20
?_4043: pop edi
    pop esi
    pop ebx
    leave
    ret
?_4044: push ebp
    mov ebp, esp
    cmp dword [ebp+10H], 101
    jz ?_4046
    cmp dword [ebp+10H], 69
    jz ?_4046
    cmp dword [ebp+10H], 102
    jnz ?_4045
    push dword [ebp+14H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_4029
    add esp, 12
    pop ebp
    ret
?_4045: push dword [ebp+18H]
    push dword [ebp+14H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_4039
    jmp ?_4047
?_4046: push dword [ebp+18H]
    push dword [ebp+14H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_4019
?_4047: add esp, 16
    pop ebp
    ret
?_4048: push edi
    mov edi, dword [esp+0CH]
    test edi, edi
    jz ?_4049
    push esi
    mov esi, dword [esp+0CH]
    push esi
    call ?_3393
    inc eax
    push eax
    push esi
    add esi, edi
    push esi
    call ?_3251
    add esp, 16
    pop esi
?_4049: pop edi
    ret
?_4050: push ebp
    mov ebp, esp
    push -1
    push ?_4968
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 28
    push ebx
    push esi
    push edi
    mov dword [ebp-18H], esp
    xor edi, edi
    cmp dword [?_5591], edi
    jnz ?_4052
    push edi
    push edi
    push 1
    pop ebx
    push ebx
    push ?_4967
    mov esi, 256
    push esi
    push edi
    call near [imp_LCMapStringW]
    test eax, eax
    jz ?_4051
    mov dword [?_5591], ebx
    jmp ?_4052
?_4051: push edi
    push edi
    push ebx
    push ?_4966
    push esi
    push edi
    call near [imp_LCMapStringA]
    test eax, eax
    je ?_4059
    mov dword [?_5591], 2
?_4052: cmp dword [ebp+14H], edi
    jle ?_4053
    push dword [ebp+14H]
    push dword [ebp+10H]
    call ?_4840
    pop ecx
    pop ecx
    mov dword [ebp+14H], eax
?_4053: mov eax, dword [?_5591]
    cmp eax, 2
    jnz ?_4054
    push dword [ebp+1CH]
    push dword [ebp+18H]
    push dword [ebp+14H]
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_LCMapStringA]
    jmp ?_4060
?_4054: cmp eax, 1
    jne ?_4059
    cmp dword [ebp+20H], edi
    jnz ?_4055
    mov eax, dword [?_5590]
    mov dword [ebp+20H], eax
?_4055: push edi
    push edi
    push dword [ebp+14H]
    push dword [ebp+10H]
    mov eax, dword [ebp+24H]
    neg eax
    sbb eax, eax
    and eax, 08H
    inc eax
    push eax
    push dword [ebp+20H]
    call near [imp_MultiByteToWideChar]
    mov ebx, eax
    mov dword [ebp-1CH], ebx
    cmp ebx, edi
    je ?_4059
    mov dword [ebp-4H], edi
    lea eax, [ebx+ebx]
    add eax, 3
    and al, 0FFFFFFFCH
    call ?_3168
    mov dword [ebp-18H], esp
    mov eax, esp
    mov dword [ebp-24H], eax
    or dword [ebp-4H], 0FFFFFFFFH
    jmp ?_4058
?_4056: push 1
    pop eax
    ret
?_4057: mov esp, dword [ebp-18H]
    xor edi, edi
    mov dword [ebp-24H], edi
    or dword [ebp-4H], 0FFFFFFFFH
    mov ebx, dword [ebp-1CH]
?_4058: cmp dword [ebp-24H], edi
    jz ?_4059
    push ebx
    push dword [ebp-24H]
    push dword [ebp+14H]
    push dword [ebp+10H]
    push 1
    push dword [ebp+20H]
    call near [imp_MultiByteToWideChar]
    test eax, eax
    jz ?_4059
    push edi
    push edi
    push ebx
    push dword [ebp-24H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_LCMapStringW]
    mov esi, eax
    mov dword [ebp-28H], esi
    cmp esi, edi
    jz ?_4059
    test byte [ebp+0DH], 04H
    jz ?_4061
    cmp dword [ebp+1CH], edi
    je ?_4067
    cmp esi, dword [ebp+1CH]
    jg ?_4059
    push dword [ebp+1CH]
    push dword [ebp+18H]
    push ebx
    push dword [ebp-24H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_LCMapStringW]
    test eax, eax
    jne ?_4067
?_4059: xor eax, eax
?_4060: lea esp, [ebp-38H]
    mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
?_4061: mov dword [ebp-4H], 1
    lea eax, [esi+esi]
    add eax, 3
    and al, 0FFFFFFFCH
    call ?_3168
    mov dword [ebp-18H], esp
    mov ebx, esp
    mov dword [ebp-20H], ebx
    or dword [ebp-4H], 0FFFFFFFFH
    jmp ?_4064
?_4062: push 1
    pop eax
    ret
?_4063: mov esp, dword [ebp-18H]
    xor edi, edi
    xor ebx, ebx
    or dword [ebp-4H], 0FFFFFFFFH
    mov esi, dword [ebp-28H]
?_4064: cmp ebx, edi
    jz ?_4059
    push esi
    push ebx
    push dword [ebp-1CH]
    push dword [ebp-24H]
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call near [imp_LCMapStringW]
    test eax, eax
    jz ?_4059
    cmp dword [ebp+1CH], edi
    push edi
    push edi
    jnz ?_4065
    push edi
    push edi
    jmp ?_4066
?_4065: push dword [ebp+1CH]
    push dword [ebp+18H]
?_4066: push esi
    push ebx
    push 544
    push dword [ebp+20H]
    call near [imp_WideCharToMultiByte]
    mov esi, eax
    cmp esi, edi
    je ?_4059
?_4067: mov eax, esi
    jmp ?_4060
?_4068: push ebp
    mov ebp, esp
    push ecx
    mov eax, dword [ebp+8H]
    lea ecx, [eax+1H]
    cmp ecx, 256
    ja ?_4069
    mov ecx, dword [?_5475]
    movzx eax, word [ecx+eax*2]
    jmp ?_4073
?_4069: mov ecx, eax
    push esi
    mov esi, dword [?_5475]
    sar ecx, 8
    movzx edx, cl
    test byte [esi+edx*2+1H], 0FFFFFF80H
    pop esi
    jz ?_4070
    and byte [ebp-2H], 00H
    mov byte [ebp-4H], cl
    mov byte [ebp-3H], al
    push 2
    jmp ?_4071
?_4070: and byte [ebp-3H], 00H
    mov byte [ebp-4H], al
    push 1
?_4071: pop eax
    lea ecx, [ebp+0AH]
    push 1
    push 0
    push 0
    push ecx
    push eax
    lea eax, [ebp-4H]
    push eax
    push 1
    call ?_4515
    add esp, 28
    test eax, eax
    jnz ?_4072
    leave
    ret
?_4072: movzx eax, word [ebp+0AH]
?_4073: and eax, dword [ebp+0CH]
    leave
    ret
ALIGN 8
?_4074: push edi
    mov edi, dword [esp+8H]
    jmp ?_4082
ALIGN 16
?_4075: mov ecx, dword [esp+4H]
    push edi
    test ecx, 3H
    jz ?_4077
?_4076: mov al, byte [ecx]
    inc ecx
    test al, al
    jz ?_4078
    test ecx, 3H
    jnz ?_4076
?_4077: mov eax, dword [ecx]
    mov edx, 2130640639
    add edx, eax
    xor eax, 0FFFFFFFFH
    xor eax, edx
    add ecx, 4
    test eax, 81010100H
    jz ?_4077
    mov eax, dword [ecx-4H]
    test al, al
    jz ?_4081
    test ah, ah
    jz ?_4080
    test eax, 0FF0000H
    jz ?_4079
    test eax, 0FF000000H
    jz ?_4078
    jmp ?_4077
?_4078: lea edi, [ecx-1H]
    jmp ?_4082
?_4079: lea edi, [ecx-2H]
    jmp ?_4082
?_4080: lea edi, [ecx-3H]
    jmp ?_4082
?_4081: lea edi, [ecx-4H]
?_4082: mov ecx, dword [esp+0CH]
    test ecx, 3H
    jz ?_4085
?_4083: mov dl, byte [ecx]
    inc ecx
    test dl, dl
    jz ?_4089
    mov byte [edi], dl
    inc edi
    test ecx, 3H
    jnz ?_4083
    jmp ?_4085
?_4084: mov dword [edi], edx
    add edi, 4
?_4085: mov edx, 2130640639
    mov eax, dword [ecx]
    add edx, eax
    xor eax, 0FFFFFFFFH
    xor eax, edx
    mov edx, dword [ecx]
    add ecx, 4
    test eax, 81010100H
    jz ?_4084
    test dl, dl
    jz ?_4089
    test dh, dh
    jz ?_4088
    test edx, 0FF0000H
    jz ?_4087
    test edx, 0FF000000H
    jz ?_4086
    jmp ?_4084
?_4086: mov dword [edi], edx
    mov eax, dword [esp+8H]
    pop edi
    ret
?_4087: mov word [edi], dx
    mov eax, dword [esp+8H]
    mov byte [edi+2H], 0
    pop edi
    ret
?_4088: mov word [edi], dx
    mov eax, dword [esp+8H]
    pop edi
    ret
?_4089: mov byte [edi], dl
    mov eax, dword [esp+8H]
    pop edi
    ret
?_4090: push ebx
    xor ebx, ebx
    cmp dword [?_5818], ebx
    push esi
    push edi
    jnz ?_4091
    call ?_4576
?_4091: mov esi, dword [?_5574]
    xor edi, edi
?_4092: mov al, byte [esi]
    cmp al, bl
    jz ?_4094
    cmp al, 61
    jz ?_4093
    inc edi
?_4093: push esi
    call ?_3393
    pop ecx
    lea esi, [esi+eax+1H]
    jmp ?_4092
?_4094: lea eax, [edi*4+4H]
    push eax
    call ?_3109
    mov esi, eax
    pop ecx
    cmp esi, ebx
    mov dword [?_5565], esi
    jnz ?_4095
    push 9
    call ?_3352
    pop ecx
?_4095: mov edi, dword [?_5574]
    cmp byte [edi], bl
    jz ?_4099
    push ebp
?_4096: push edi
    call ?_3393
    mov ebp, eax
    pop ecx
    inc ebp
    cmp byte [edi], 61
    jz ?_4098
    push ebp
    call ?_3109
    cmp eax, ebx
    pop ecx
    mov dword [esi], eax
    jnz ?_4097
    push 9
    call ?_3352
    pop ecx
?_4097: push edi
    push dword [esi]
    call ?_4074
    pop ecx
    add esi, 4
    pop ecx
?_4098: add edi, ebp
    cmp byte [edi], bl
    jnz ?_4096
    pop ebp
?_4099: push dword [?_5574]
    call ?_3158
    pop ecx
    mov dword [?_5574], ebx
    mov dword [esi], ebx
    pop edi
    pop esi
    mov dword [?_5817], 1
    pop ebx
    ret
?_4100: push ebp
    mov ebp, esp
    push ecx
    push ecx
    push ebx
    xor ebx, ebx
    cmp dword [?_5818], ebx
    push esi
    push edi
    jnz ?_4101
    call ?_4576
?_4101: mov esi, ?_5592
    push 260
    push esi
    push ebx
    call near [imp_GetModuleFileNameA]
    mov eax, dword [?_5815]
    mov dword [?_5568], esi
    mov edi, esi
    cmp byte [eax], bl
    jz ?_4102
    mov edi, eax
?_4102: lea eax, [ebp-8H]
    push eax
    lea eax, [ebp-4H]
    push eax
    push ebx
    push ebx
    push edi
    call ?_4104
    mov eax, dword [ebp-8H]
    mov ecx, dword [ebp-4H]
    lea eax, [eax+ecx*4]
    push eax
    call ?_3109
    mov esi, eax
    add esp, 24
    cmp esi, ebx
    jnz ?_4103
    push 8
    call ?_3352
    pop ecx
?_4103: lea eax, [ebp-8H]
    push eax
    lea eax, [ebp-4H]
    push eax
    mov eax, dword [ebp-4H]
    lea eax, [esi+eax*4]
    push eax
    push esi
    push edi
    call ?_4104
    mov eax, dword [ebp-4H]
    add esp, 20
    dec eax
    mov dword [?_5564], esi
    pop edi
    pop esi
    mov dword [?_5563], eax
    pop ebx
    leave
    ret
?_4104: push ebp
    mov ebp, esp
    mov ecx, dword [ebp+18H]
    mov eax, dword [ebp+14H]
    push ebx
    push esi
    and dword [ecx], 00H
    mov esi, dword [ebp+10H]
    push edi
    mov edi, dword [ebp+0CH]
    mov dword [eax], 1
    mov eax, dword [ebp+8H]
    test edi, edi
    jz ?_4105
    mov dword [edi], esi
    add edi, 4
    mov dword [ebp+0CH], edi
?_4105: cmp byte [eax], 34
    jnz ?_4110
?_4106: mov dl, byte [eax+1H]
    inc eax
    cmp dl, 34
    jz ?_4108
    test dl, dl
    jz ?_4108
    movzx edx, dl
    test byte [?_5796+edx], 04H
    jz ?_4107
    inc dword [ecx]
    test esi, esi
    jz ?_4107
    mov dl, byte [eax]
    mov byte [esi], dl
    inc esi
    inc eax
?_4107: inc dword [ecx]
    test esi, esi
    jz ?_4106
    mov dl, byte [eax]
    mov byte [esi], dl
    inc esi
    jmp ?_4106
?_4108: inc dword [ecx]
    test esi, esi
    jz ?_4109
    and byte [esi], 00H
    inc esi
?_4109: cmp byte [eax], 34
    jnz ?_4117
    inc eax
    jmp ?_4117
?_4110: inc dword [ecx]
    test esi, esi
    jz ?_4111
    mov dl, byte [eax]
    mov byte [esi], dl
    inc esi
?_4111: mov dl, byte [eax]
    inc eax
    movzx ebx, dl
    test byte [?_5796+ebx], 04H
    jz ?_4113
    inc dword [ecx]
    test esi, esi
    jz ?_4112
    mov bl, byte [eax]
    mov byte [esi], bl
    inc esi
?_4112: inc eax
?_4113: cmp dl, 32
    jz ?_4114
    test dl, dl
    jz ?_4115
    cmp dl, 9
    jnz ?_4110
?_4114: test dl, dl
    jnz ?_4116
?_4115: dec eax
    jmp ?_4117
?_4116: test esi, esi
    jz ?_4117
    and byte [esi-1H], 00H
?_4117: and dword [ebp+18H], 00H
?_4118: cmp byte [eax], 0
    je ?_4140
?_4119: mov dl, byte [eax]
    cmp dl, 32
    jz ?_4120
    cmp dl, 9
    jnz ?_4121
?_4120: inc eax
    jmp ?_4119
?_4121: cmp byte [eax], 0
    je ?_4140
    test edi, edi
    jz ?_4122
    mov dword [edi], esi
    add edi, 4
    mov dword [ebp+0CH], edi
?_4122: mov edx, dword [ebp+14H]
    inc dword [edx]
?_4123: mov dword [ebp+8H], 1
    xor ebx, ebx
?_4124: cmp byte [eax], 92
    jnz ?_4125
    inc eax
    inc ebx
    jmp ?_4124
?_4125: cmp byte [eax], 34
    jnz ?_4129
    test bl, 01H
    jnz ?_4128
    xor edi, edi
    cmp dword [ebp+18H], edi
    jz ?_4126
    cmp byte [eax+1H], 34
    lea edx, [eax+1H]
    jnz ?_4126
    mov eax, edx
    jmp ?_4127
?_4126: mov dword [ebp+8H], edi
?_4127: mov edi, dword [ebp+0CH]
    xor edx, edx
    cmp dword [ebp+18H], edx
    sete dl
    mov dword [ebp+18H], edx
?_4128: shr ebx, 1
?_4129: mov edx, ebx
    dec ebx
    test edx, edx
    jz ?_4132
    inc ebx
?_4130: test esi, esi
    jz ?_4131
    mov byte [esi], 92
    inc esi
?_4131: inc dword [ecx]
    dec ebx
    jnz ?_4130
?_4132: mov dl, byte [eax]
    test dl, dl
    jz ?_4138
    cmp dword [ebp+18H], 0
    jnz ?_4133
    cmp dl, 32
    jz ?_4138
    cmp dl, 9
    jz ?_4138
?_4133: cmp dword [ebp+8H], 0
    jz ?_4137
    test esi, esi
    jz ?_4135
    movzx ebx, dl
    test byte [?_5796+ebx], 04H
    jz ?_4134
    mov byte [esi], dl
    inc esi
    inc eax
    inc dword [ecx]
?_4134: mov dl, byte [eax]
    mov byte [esi], dl
    inc esi
    jmp ?_4136
?_4135: movzx edx, dl
    test byte [?_5796+edx], 04H
    jz ?_4136
    inc eax
    inc dword [ecx]
?_4136: inc dword [ecx]
?_4137: inc eax
    jmp ?_4123
?_4138: test esi, esi
    jz ?_4139
    and byte [esi], 00H
    inc esi
?_4139: inc dword [ecx]
    jmp ?_4118
?_4140: test edi, edi
    jz ?_4141
    and dword [edi], 00H
?_4141: mov eax, dword [ebp+14H]
    pop edi
    pop esi
    pop ebx
    inc dword [eax]
    pop ebp
    ret
?_4142: push ecx
    push ecx
    mov eax, dword [?_5593]
    push ebx
    push ebp
    mov ebp, dword [imp_GetEnvironmentStringsW]
    push esi
    push edi
    xor ebx, ebx
    xor esi, esi
    xor edi, edi
    cmp eax, ebx
    jnz ?_4144
    call ebp
    mov esi, eax
    cmp esi, ebx
    jz ?_4143
    mov dword [?_5593], 1
    jmp ?_4145
?_4143: call near [imp_GetEnvironmentStrings]
    mov edi, eax
    cmp edi, ebx
    je ?_4158
    mov dword [?_5593], 2
    jmp ?_4152
?_4144: cmp eax, 1
    jne ?_4151
?_4145: cmp esi, ebx
    jnz ?_4146
    call ebp
    mov esi, eax
    cmp esi, ebx
    je ?_4158
?_4146: cmp word [esi], bx
    mov eax, esi
    jz ?_4148
?_4147: inc eax
    inc eax
    cmp word [eax], bx
    jnz ?_4147
    inc eax
    inc eax
    cmp word [eax], bx
    jnz ?_4147
?_4148: sub eax, esi
    mov edi, dword [imp_WideCharToMultiByte]
    sar eax, 1
    push ebx
    push ebx
    inc eax
    push ebx
    push ebx
    push eax
    push esi
    push ebx
    push ebx
    mov dword [esp+34H], eax
    call edi
    mov ebp, eax
    cmp ebp, ebx
    jz ?_4150
    push ebp
    call ?_3109
    cmp eax, ebx
    pop ecx
    mov dword [esp+10H], eax
    jz ?_4150
    push ebx
    push ebx
    push ebp
    push eax
    push dword [esp+24H]
    push esi
    push ebx
    push ebx
    call edi
    test eax, eax
    jnz ?_4149
    push dword [esp+10H]
    call ?_3158
    pop ecx
    mov dword [esp+10H], ebx
?_4149: mov ebx, dword [esp+10H]
?_4150: push esi
    call near [imp_FreeEnvironmentStringsW]
    mov eax, ebx
    jmp ?_4159
?_4151: cmp eax, 2
    jnz ?_4158
?_4152: cmp edi, ebx
    jnz ?_4153
    call near [imp_GetEnvironmentStrings]
    mov edi, eax
    cmp edi, ebx
    jz ?_4158
?_4153: cmp byte [edi], bl
    mov eax, edi
    jz ?_4155
?_4154: inc eax
    cmp byte [eax], bl
    jnz ?_4154
    inc eax
    cmp byte [eax], bl
    jnz ?_4154
?_4155: sub eax, edi
    inc eax
    mov ebp, eax
    push ebp
    call ?_3109
    mov esi, eax
    pop ecx
    cmp esi, ebx
    jnz ?_4156
    xor esi, esi
    jmp ?_4157
?_4156: push ebp
    push edi
    push esi
    call ?_3909
    add esp, 12
?_4157: push edi
    call near [imp_FreeEnvironmentStringsA]
    mov eax, esi
    jmp ?_4159
?_4158: xor eax, eax
?_4159: pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    pop ecx
    ret
?_4160: mov eax, dword [?_5575]
    cmp eax, 1
    jz ?_4161
    test eax, eax
    jnz ?_4163
    cmp dword [?_5576], 1
    jnz ?_4163
?_4161: push 252
    call ?_4164
    mov eax, dword [?_5594]
    pop ecx
    test eax, eax
    jz ?_4162
    call eax
?_4162: push 255
    call ?_4164
    pop ecx
?_4163: ret
?_4164: push ebp
    mov ebp, esp
    sub esp, 420
    mov edx, dword [ebp+8H]
    xor ecx, ecx
    mov eax, ?_5479
?_4165: cmp edx, dword [eax]
    jz ?_4166
    add eax, 8
    inc ecx
    cmp eax, ?_5481
    jl ?_4165
?_4166: push esi
    mov esi, ecx
    shl esi, 3
    cmp edx, dword [?_5479+esi]
    jne ?_4171
    mov eax, dword [?_5575]
    cmp eax, 1
    je ?_4170
    test eax, eax
    jnz ?_4167
    cmp dword [?_5576], 1
    je ?_4170
?_4167: cmp edx, 252
    je ?_4171
    lea eax, [ebp-1A4H]
    push 260
    push eax
    push 0
    call near [imp_GetModuleFileNameA]
    test eax, eax
    jnz ?_4168
    lea eax, [ebp-1A4H]
    push ?_4990
    push eax
    call ?_4074
    pop ecx
    pop ecx
?_4168: lea eax, [ebp-1A4H]
    push edi
    push eax
    lea edi, [ebp-1A4H]
    call ?_3393
    inc eax
    pop ecx
    cmp eax, 60
    jbe ?_4169
    lea eax, [ebp-1A4H]
    push eax
    call ?_3393
    mov edi, eax
    lea eax, [ebp-1A4H]
    sub eax, 59
    push 3
    add edi, eax
    push ?_4989
    push edi
    call ?_3188
    add esp, 16
?_4169: lea eax, [ebp-0A0H]
    push ?_4988
    push eax
    call ?_4074
    lea eax, [ebp-0A0H]
    push edi
    push eax
    call ?_4075
    lea eax, [ebp-0A0H]
    push ?_4987
    push eax
    call ?_4075
    push dword [?_5480+esi]
    lea eax, [ebp-0A0H]
    push eax
    call ?_4075
    push 73744
    lea eax, [ebp-0A0H]
    push ?_4986
    push eax
    call ?_4578
    add esp, 44
    pop edi
    jmp ?_4171
?_4170: lea eax, [ebp+8H]
    lea esi, [?_5480+esi]
    push 0
    push eax
    push dword [esi]
    call ?_3393
    pop ecx
    push eax
    push dword [esi]
    push -12
    call near [imp_GetStdHandle]
    push eax
    call near [imp_WriteFile]
?_4171: pop esi
    leave
    ret
?_4172: push ebp
    mov ebp, esp
    push -1
    push ?_4991
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 24
    push ebx
    push esi
    push edi
    mov esi, dword [ebp+8H]
    imul esi, dword [ebp+0CH]
    mov dword [ebp+0CH], esi
    mov dword [ebp-1CH], esi
    cmp esi, -32
    ja ?_4174
    xor ebx, ebx
    cmp esi, ebx
    jnz ?_4173
    push 1
    pop esi
?_4173: add esi, 15
    and esi, 0FFFFFFF0H
    mov dword [ebp+0CH], esi
    jmp ?_4175
?_4174: xor ebx, ebx
?_4175: mov dword [ebp-20H], ebx
    cmp esi, -32
    ja ?_4182
    mov eax, dword [?_5808]
    cmp eax, 3
    jnz ?_4178
    mov edi, dword [ebp-1CH]
    cmp edi, dword [?_5806]
    ja ?_4180
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], ebx
    push edi
    call ?_3697
    pop ecx
    mov dword [ebp-20H], eax
    or dword [ebp-4H], 0FFFFFFFFH
    call ?_4177
    cmp dword [ebp-20H], ebx
    jz ?_4181
    push dword [ebp-1CH]
    jmp ?_4179
?_4176: xor ebx, ebx
    mov esi, dword [ebp+0CH]
?_4177: push 9
    call ?_3615
    pop ecx
    ret
?_4178: cmp eax, 2
    jnz ?_4180
    cmp esi, dword [?_5467]
    ja ?_4180
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], 1
    mov eax, esi
    shr eax, 4
    push eax
    call ?_3808
    pop ecx
    mov dword [ebp-20H], eax
    or dword [ebp-4H], 0FFFFFFFFH
    call ?_4184
    cmp dword [ebp-20H], ebx
    jz ?_4181
    push esi
?_4179: push ebx
    push dword [ebp-20H]
    call ?_4392
    add esp, 12
?_4180: cmp dword [ebp-20H], ebx
    jnz ?_4185
?_4181: push esi
    push 8
    push dword [?_5807]
    call near [imp_HeapAlloc]
    mov dword [ebp-20H], eax
?_4182: cmp dword [ebp-20H], ebx
    jnz ?_4185
    cmp dword [?_5585], ebx
    jz ?_4185
    push esi
    call ?_3635
    pop ecx
    test eax, eax
    jne ?_4175
    jmp ?_4186
?_4183: xor ebx, ebx
    mov esi, dword [ebp+0CH]
?_4184: push 9
    call ?_3615
    pop ecx
    ret
?_4185: mov eax, dword [ebp-20H]
?_4186: mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
